"""
generation/traces.py — Complete, secret-redacted query trace helper for Ragify (Phase H0+).

Captures per-query observability across routing, cache, retrieval stages, evidence gate,
context enrichment, prompt assembly, LLM output, verification, and stage latencies without
changing pipeline behaviour.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

TRACE_FINAL_STATUSES = (
    "answered",
    "insufficient_evidence",
    "verification_failed",
    "out_of_scope",
    "clarification_needed",
    "provider_error",
)

_SENSITIVE_KEY_RE = re.compile(
    r"(?:api[_-]?key|password|passwd|secret|authorization|credential|(?:^|[_-])(?:access|auth|bearer|csrf|jwt|master|refresh|session)[_-]?token|^token$)",
    re.IGNORECASE,
)

_SECRET_PATTERNS = (
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"locus_sk_[A-Za-z0-9_-]+"), "[REDACTED_LOCUS_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9_-]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE), "Bearer [REDACTED]"),
    (
        re.compile(r"(postgresql(?:\+\w+)?://[^:\s/]+:)[^@\s]+(@)"),
        r"\1[REDACTED]\2",
    ),
)


def new_trace_id() -> str:
    """Return a globally unique, URL-safe trace identifier."""
    return f"tr_{uuid.uuid4().hex[:24]}"


def redact_secrets(value: Any) -> Any:
    """Recursively redact credential-like strings and sensitive keys before persisting traces."""
    if value is None:
        return None
    if isinstance(value, str):
        redacted = value
        for pattern, replacement in _SECRET_PATTERNS:
            redacted = pattern.sub(replacement, redacted)
        return redacted
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _SENSITIVE_KEY_RE.search(key_str) and not key_str.endswith("_hash"):
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = redact_secrets(v)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [redact_secrets(item) for item in value]
    return value


def hash_history(history: Optional[List[Dict[str, Any]]]) -> Optional[str]:
    """Compute a deterministic SHA-256 hash of normalized conversation history."""
    if not history:
        return None
    normalized = [
        {
            "role": str(turn.get("role", "")).strip().lower(),
            "content": str(turn.get("content", "")).strip(),
        }
        for turn in history
        if isinstance(turn, dict)
    ]
    if not normalized:
        return None
    payload = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def map_trace_final_status(raw_status: Optional[str]) -> str:
    """Normalize runtime statuses onto the canonical Phase H0 trace status taxonomy."""
    s = (raw_status or "").strip().lower()
    if s in ("answered", "success"):
        return "answered"
    if s in ("insufficient_evidence", "empty"):
        return "insufficient_evidence"
    if s == "out_of_scope":
        return "out_of_scope"
    if s == "clarification_needed":
        return "clarification_needed"
    if s in ("llm_error", "provider_error", "errored"):
        return "provider_error"
    return "verification_failed"


def extract_retrieved_chunk_traces(
    chunks: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Extract chunk IDs and per-stage scores (dense, lexical, RRF, rerank) from retrieved items."""
    out: List[Dict[str, Any]] = []
    if not chunks:
        return out
    for idx, ch in enumerate(chunks, start=1):
        sig = ch.get("signals") or {}
        if not isinstance(sig, dict):
            sig = {}
        out.append({
            "chunk_id": ch.get("chunk_id"),
            "rank": idx,
            "dense_score": sig.get("dense_score"),
            "lexical_score": sig.get("bm25_score") if sig.get("bm25_score") is not None else sig.get("lexical_score"),
            "rrf_score": sig.get("rrf_score"),
            "rerank_score": sig.get("rerank_score"),
            "final_score": ch.get("score"),
        })
    return out


def record_query_trace(
    db: Optional[Session],
    *,
    trace_id: Optional[str] = None,
    tenant_id: Optional[int] = None,
    query_id: Optional[int] = None,
    raw_query: str = "",
    history: Optional[List[Dict[str, Any]]] = None,
    history_hash: Optional[str] = None,
    condensed_query: Optional[str] = None,
    features: Optional[Dict[str, Any]] = None,
    route: Optional[str] = None,
    route_reason: Optional[str] = None,
    cache_decision: Optional[Dict[str, Any]] = None,
    retrieved_chunks: Optional[List[Dict[str, Any]]] = None,
    gate_inputs: Optional[Dict[str, Any]] = None,
    gate_decision: Optional[str] = None,
    enrichment_chunk_ids: Optional[List[int]] = None,
    final_prompt_chunk_ids: Optional[List[int]] = None,
    model_name: Optional[str] = None,
    model_params: Optional[Dict[str, Any]] = None,
    raw_llm_output: Optional[str] = None,
    verifier_results: Optional[Dict[str, Any]] = None,
    final_status: str = "answered",
    latency_ms: Optional[Dict[str, Any]] = None,
    pipeline_config_id: Optional[int] = None,
    pipeline_config_version: Optional[str] = None,
) -> str:
    """Persist a complete redacted QueryTrace record and return its trace_id."""
    tid = trace_id or new_trace_id()
    if db is None:
        return tid

    try:
        from db import QueryTrace, describe_exception_safely, raw_sql_tenant, safe_json

        resolved_tid = tenant_id
        if resolved_tid is None:
            resolved_tid = raw_sql_tenant(db) or 1

        row = QueryTrace(
            tenant_id=int(resolved_tid),
            trace_id=tid,
            query_id=query_id,
            raw_query=redact_secrets(raw_query) or "",
            history_hash=history_hash if history_hash is not None else hash_history(history),
            condensed_query=redact_secrets(condensed_query),
            features=safe_json(redact_secrets(features)) if features is not None else None,
            route=route,
            route_reason=redact_secrets(route_reason),
            cache_decision=safe_json(redact_secrets(cache_decision)) if cache_decision is not None else None,
            retrieved_chunks=safe_json(retrieved_chunks) if retrieved_chunks is not None else None,
            gate_inputs=safe_json(redact_secrets(gate_inputs)) if gate_inputs is not None else None,
            gate_decision=gate_decision,
            enrichment_chunk_ids=safe_json(enrichment_chunk_ids) if enrichment_chunk_ids is not None else None,
            final_prompt_chunk_ids=safe_json(final_prompt_chunk_ids) if final_prompt_chunk_ids is not None else None,
            model_name=model_name,
            model_params=safe_json(redact_secrets(model_params)) if model_params is not None else None,
            raw_llm_output=redact_secrets(raw_llm_output),
            verifier_results=safe_json(redact_secrets(verifier_results)) if verifier_results is not None else None,
            final_status=map_trace_final_status(final_status),
            latency_ms=safe_json(latency_ms) if latency_ms is not None else None,
            pipeline_config_id=pipeline_config_id,
            pipeline_config_version=pipeline_config_version,
            created_at=datetime.now(timezone.utc),
        )
        db.add(row)
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        try:
            from db import describe_exception_safely
            logger.warning("Failed to record query trace %s: %s", tid, describe_exception_safely(exc))
        except Exception:
            logger.warning("Failed to record query trace %s: %s", tid, type(exc).__name__)
    return tid
