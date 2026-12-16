"""
evaluation/online_loop.py — Phase H8 Online Observability, Failure Inbox & Feedback Loop (F12).

Connects production redacted `QueryTrace` records + `QueryFeedback` (linked by `trace_id`) to:
1. Failure Inbox: flags `verification_failed`, `weak_evidence`, thumbs-down, and low-groundedness traces.
2. Promote-to-Gold-Set: converts flagged production traces into draft `EvalItem` entries in a target
   `EvalSuite` (`split="dev"` by default until reviewed) and runs `lint_eval_suite`.
3. Production Metrics: computes abstention rate, verification failure rate, cache hit rate,
   per-stage p50/p95 latencies, and groundedness sample scores with documented `unmeasured_default`
   alert thresholds.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import HTTPException
from sqlalchemy.orm import Session

from db import EvalItem, EvalSuite, QueryFeedback, QueryTrace, safe_json
from evaluation.engine import create_suite_item, lint_eval_suite
from generation.traces import redact_secrets


# Documented production alert thresholds (explicitly marked unmeasured_default until tuned on live traffic)
PRODUCTION_ALERT_THRESHOLDS: Dict[str, Any] = {
    "threshold_status": "unmeasured_default",
    "verification_failure_rate_max": 0.05,
    "abstention_rate_max": 0.35,
    "thumbs_down_rate_max": 0.10,
    "groundedness_sample_min": 0.85,
    "p95_total_latency_ms_max": 8000.0,
}


def _extract_groundedness_ratio(verifier_results: Optional[Dict[str, Any]]) -> Optional[float]:
    if not isinstance(verifier_results, dict) or not verifier_results:
        return None
    total = verifier_results.get("total_claims")
    passed = verifier_results.get("passed_claims")
    if isinstance(total, (int, float)) and total > 0 and isinstance(passed, (int, float)):
        return round(float(passed) / float(total), 4)
    if "verified" in verifier_results and isinstance(verifier_results["verified"], bool):
        return 1.0 if verifier_results["verified"] else 0.0
    return None


def _classify_trace_failure_reasons(
    tr: QueryTrace,
    feedbacks: List[QueryFeedback],
    *,
    low_groundedness_threshold: float = 0.80,
) -> List[str]:
    reasons: List[str] = []
    if (tr.final_status or "").lower() == "verification_failed":
        reasons.append("verification_failed")
    if (tr.gate_decision or "").lower() == "weak_evidence":
        reasons.append("weak_evidence")
    elif (tr.gate_decision or "").lower() == "insufficient_evidence" and any(
        (fb.rating or "").lower() == "down" for fb in feedbacks
    ):
        reasons.append("insufficient_evidence_thumbs_down")
    if any((fb.rating or "").lower() == "down" for fb in feedbacks):
        reasons.append("thumbs_down")
    grounded = _extract_groundedness_ratio(tr.verifier_results)
    if grounded is not None and grounded < low_groundedness_threshold:
        reasons.append("low_faithfulness")
    return reasons


def submit_trace_feedback(
    db: Session,
    *,
    tenant_id: int,
    trace_id: str,
    rating: str,
    reason: Optional[str] = None,
    comment: Optional[str] = None,
) -> QueryFeedback:
    """Persist thumbs up/down feedback tied directly to `trace_id` (and `query_id` if present)."""
    if rating not in ("up", "down"):
        raise HTTPException(status_code=400, detail="rating must be 'up' or 'down'")
    tr = (
        db.query(QueryTrace)
        .filter(QueryTrace.trace_id == trace_id, QueryTrace.tenant_id == tenant_id)
        .first()
    )
    if not tr:
        raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")

    fb = QueryFeedback(
        tenant_id=tenant_id,
        query_id=tr.query_id,
        trace_id=tr.trace_id,
        rating=rating,
        reason=reason,
        comment=redact_secrets(comment) if comment else None,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


def list_failure_inbox(
    db: Session,
    *,
    tenant_id: int,
    status_filter: Optional[str] = "open",
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """List redacted production traces flagged for review and gold-set promotion."""
    q = db.query(QueryTrace).filter(QueryTrace.tenant_id == tenant_id)
    if status_filter and status_filter != "all":
        q = q.filter(QueryTrace.inbox_status == status_filter)
    traces = q.order_by(QueryTrace.created_at.desc(), QueryTrace.id.desc()).limit(max(limit * 4, 200)).all()

    trace_ids = [t.trace_id for t in traces if t.trace_id]
    query_ids = [t.query_id for t in traces if t.query_id is not None]
    fb_by_trace: Dict[str, List[QueryFeedback]] = {}
    fb_by_query: Dict[int, List[QueryFeedback]] = {}
    if trace_ids or query_ids:
        fb_rows = db.query(QueryFeedback).filter(QueryFeedback.tenant_id == tenant_id).all()
        for fb in fb_rows:
            if fb.trace_id and fb.trace_id in trace_ids:
                fb_by_trace.setdefault(fb.trace_id, []).append(fb)
            elif fb.query_id is not None and fb.query_id in query_ids:
                fb_by_query.setdefault(fb.query_id, []).append(fb)

    flagged: List[Dict[str, Any]] = []
    for tr in traces:
        fbs = fb_by_trace.get(tr.trace_id, []) or (fb_by_query.get(tr.query_id, []) if tr.query_id else [])
        reasons = _classify_trace_failure_reasons(tr, fbs)
        if not reasons:
            continue
        flagged.append({
            "trace_id": tr.trace_id,
            "query_id": tr.query_id,
            "raw_query": redact_secrets(tr.raw_query),
            "condensed_query": redact_secrets(tr.condensed_query),
            "route": tr.route,
            "gate_decision": tr.gate_decision,
            "final_status": tr.final_status,
            "groundedness_score": _extract_groundedness_ratio(tr.verifier_results),
            "verifier_results": redact_secrets(tr.verifier_results),
            "raw_llm_output": redact_secrets((tr.raw_llm_output or "")[:500]) if tr.raw_llm_output else None,
            "failure_reasons": reasons,
            "feedback": [
                {
                    "id": f.id,
                    "rating": f.rating,
                    "reason": f.reason,
                    "comment": redact_secrets(f.comment),
                    "created_at": f.created_at.isoformat() if f.created_at else None,
                }
                for f in fbs
            ],
            "inbox_status": getattr(tr, "inbox_status", "open"),
            "promoted_eval_item_id": getattr(tr, "promoted_eval_item_id", None),
            "created_at": tr.created_at.isoformat() if tr.created_at else None,
        })

    page = flagged[offset : offset + limit]
    return {
        "total": len(flagged),
        "items": page,
    }


def promote_trace_to_suite(
    db: Session,
    *,
    tenant_id: int,
    trace_id: str,
    suite_id: int,
    item_type: Optional[str] = None,
    expected_route: Optional[str] = None,
    expected_facts: Optional[List[str]] = None,
    expected_evidence: Optional[List[Dict[str, Any]]] = None,
    reference_answer: Optional[str] = None,
    reviewed: bool = False,
    split: Optional[str] = None,
) -> Dict[str, Any]:
    """Promote a flagged trace from the Failure Inbox into an EvalSuite and lint it."""
    tr = (
        db.query(QueryTrace)
        .filter(QueryTrace.trace_id == trace_id, QueryTrace.tenant_id == tenant_id)
        .first()
    )
    if not tr:
        raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")

    suite = db.query(EvalSuite).filter(EvalSuite.id == suite_id, EvalSuite.tenant_id == tenant_id).first()
    if not suite:
        raise HTTPException(status_code=404, detail=f"EvalSuite {suite_id} not found.")

    inferred_type = item_type or (
        "unanswerable" if tr.final_status == "insufficient_evidence" else "answerable"
    )
    target_split = split or ("holdout" if reviewed else "dev")
    item_data = {
        "question": tr.raw_query,
        "item_type": inferred_type,
        "expected_route": expected_route or tr.route,
        "expected_facts": expected_facts or [],
        "expected_evidence": expected_evidence or [],
        "reference_answer": reference_answer,
        "origin": "failure_inbox",
        "reviewed": bool(reviewed),
        "split": target_split,
        "tags": ["failure_inbox", f"status:{tr.final_status}"],
    }
    item = create_suite_item(db, suite_id, item_data)
    tr.inbox_status = "promoted"
    tr.promoted_eval_item_id = item.id
    db.commit()

    lint_report = lint_eval_suite(db, suite_id)
    item_lint = next((x for x in (lint_report.get("items") or []) if x.get("item_id") == item.id), {})
    db.refresh(item)
    return {
        "trace_id": tr.trace_id,
        "suite_id": suite_id,
        "eval_item_id": item.id,
        "split": item.split,
        "reviewed": bool(item.reviewed),
        "lint_failed": bool(item_lint.get("lint_failed", False)),
        "lint_failures": list(item_lint.get("failures", [])),
        "lint": lint_report,
    }


def compute_production_metrics(
    db: Session,
    *,
    tenant_id: int,
    window_hours: int = 24,
) -> Dict[str, Any]:
    """Compute core production RAG reliability metrics over redacted QueryTrace & QueryFeedback."""
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=max(1, int(window_hours)))
    traces = (
        db.query(QueryTrace)
        .filter(QueryTrace.tenant_id == tenant_id, QueryTrace.created_at >= cutoff)
        .all()
    )
    feedbacks = (
        db.query(QueryFeedback)
        .filter(QueryFeedback.tenant_id == tenant_id, QueryFeedback.created_at >= cutoff)
        .all()
    )

    total_q = len(traces)
    abst_cnt = sum(1 for t in traces if (t.final_status or "").lower() in ("insufficient_evidence", "clarification_needed"))
    ver_fail_cnt = sum(1 for t in traces if (t.final_status or "").lower() == "verification_failed")
    cache_hits = sum(1 for t in traces if isinstance(t.cache_decision, dict) and t.cache_decision.get("hit") is True)

    grounded_scores: List[float] = []
    stage_lat: Dict[str, List[float]] = {k: [] for k in ("total", "condense", "dense", "lexical", "rerank", "generate", "verify")}
    for tr in traces:
        g = _extract_groundedness_ratio(tr.verifier_results)
        if g is not None:
            grounded_scores.append(g)
        lats = tr.latency_ms if isinstance(tr.latency_ms, dict) else {}
        for sk in stage_lat:
            val = lats.get(sk)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                stage_lat[sk].append(float(val))

    per_stage_latency: Dict[str, Any] = {}
    for sk, vals in stage_lat.items():
        if vals:
            arr = np.asarray(vals, dtype=np.float64)
            per_stage_latency[sk] = {
                "p50_ms": round(float(np.percentile(arr, 50)), 2),
                "p95_ms": round(float(np.percentile(arr, 95)), 2),
                "n": len(vals),
            }
        else:
            per_stage_latency[sk] = {"p50_ms": None, "p95_ms": None, "n": 0}

    fb_total = len(feedbacks)
    fb_down = sum(1 for f in feedbacks if (f.rating or "").lower() == "down")

    abst_rate = round(abst_cnt / total_q, 4) if total_q else None
    ver_fail_rate = round(ver_fail_cnt / total_q, 4) if total_q else None
    cache_hit_rate = round(cache_hits / total_q, 4) if total_q else None
    thumbs_down_rate = round(fb_down / fb_total, 4) if fb_total else None
    grounded_mean = round(float(np.mean(grounded_scores)), 4) if grounded_scores else None

    alerts: List[Dict[str, Any]] = []
    if ver_fail_rate is not None and ver_fail_rate > PRODUCTION_ALERT_THRESHOLDS["verification_failure_rate_max"]:
        alerts.append({"metric": "verification_failure_rate", "value": ver_fail_rate, "threshold": PRODUCTION_ALERT_THRESHOLDS["verification_failure_rate_max"], "threshold_status": "unmeasured_default"})
    if abst_rate is not None and abst_rate > PRODUCTION_ALERT_THRESHOLDS["abstention_rate_max"]:
        alerts.append({"metric": "abstention_rate", "value": abst_rate, "threshold": PRODUCTION_ALERT_THRESHOLDS["abstention_rate_max"], "threshold_status": "unmeasured_default"})
    if thumbs_down_rate is not None and thumbs_down_rate > PRODUCTION_ALERT_THRESHOLDS["thumbs_down_rate_max"]:
        alerts.append({"metric": "thumbs_down_rate", "value": thumbs_down_rate, "threshold": PRODUCTION_ALERT_THRESHOLDS["thumbs_down_rate_max"], "threshold_status": "unmeasured_default"})
    if grounded_mean is not None and grounded_mean < PRODUCTION_ALERT_THRESHOLDS["groundedness_sample_min"]:
        alerts.append({"metric": "groundedness_sample_score", "value": grounded_mean, "threshold": PRODUCTION_ALERT_THRESHOLDS["groundedness_sample_min"], "threshold_status": "unmeasured_default"})
    tot_p95 = per_stage_latency["total"]["p95_ms"]
    if tot_p95 is not None and tot_p95 > PRODUCTION_ALERT_THRESHOLDS["p95_total_latency_ms_max"]:
        alerts.append({"metric": "p95_total_latency_ms", "value": tot_p95, "threshold": PRODUCTION_ALERT_THRESHOLDS["p95_total_latency_ms_max"], "threshold_status": "unmeasured_default"})

    return {
        "window_hours": window_hours,
        "total_queries": total_q,
        "total_feedback": fb_total,
        "abstention_rate": abst_rate,
        "verification_failure_rate": ver_fail_rate,
        "cache_hit_rate": cache_hit_rate,
        "thumbs_down_rate": thumbs_down_rate,
        "groundedness_sample_score": grounded_mean,
        "groundedness_sample_n": len(grounded_scores),
        "per_stage_latency": per_stage_latency,
        "alert_thresholds": PRODUCTION_ALERT_THRESHOLDS,
        "active_alerts": alerts,
    }
