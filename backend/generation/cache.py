"""
generation/cache.py — Phase H4 Scoped, Version-Pinned, Entity-Guarded Semantic Cache (F4).

Security & correctness guarantees:
- Cache key isolation: (tenant_id, scope_hash [source_ids + access scope], kb_version [active SourceVersions + IndexRuns],
  pipeline_config_version, answer_language) + TTL expiration (`expires_at`).
- Route & identifier bypass: never serves/stores semantic cache for `structured`, `exact`, or identifier queries.
- Write-side safety: only caches verified `answered` answers passing the `pass` evidence gate (`weak_evidence` and
  `insufficient_evidence` are never cached by default).
- Two-tier lookup: normalized exact string match Tier 1 -> cosine similarity + entity/number/date/negation/identifier
  guard Tier 2.
- Explicit invalidation on Source delete/refresh, SourceVersion create/approve/delete, cleaning approval/apply,
  and PipelineConfig changes.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel
from sqlalchemy.orm import Session

import config

CACHE_THRESHOLD_CALIBRATION_MEASURED = "h4_attack_sweep_v1 (dev attack_false_hit=0.0, paraphrase_hit=0.3333)"
CACHE_THRESHOLD_CALIBRATION_DEFAULT = CACHE_THRESHOLD_CALIBRATION_MEASURED

# Strict entity identifiers that must bypass the semantic cache altogether
_STRICT_IDENTIFIER_RE = re.compile(
    r"\b(?:"
    r"[A-Z]{2,12}[-_]\d+[A-Za-z0-9_-]*"
    r"|[A-Z]{2,6}\d{2,}[A-Za-z0-9]*"
    r"|#\d{2,}"
    r"|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r")\b"
)

# Broader code/tier tokens compared strictly in entity/number guard
_GUARD_TOKEN_RE = re.compile(
    r"\b(?:[A-Za-z]+[-_.]?\d+[A-Za-z0-9._-]*|\d+[-_][A-Za-z0-9_-]+)\b"
)

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_-])\d[\d,]*(?:\.\d+)?%?(?![A-Za-z0-9_-])")
_DATE_RE = re.compile(
    r"\b(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|(?:19|20)\d{2}"
    r"|q[1-4]\s*(?:[-/]?\s*(?:19|20)?\d{2})?"
    r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(?:\d{1,2},?\s*)?(?:19|20)\d{2}"
    r")\b",
    re.IGNORECASE,
)

_NEGATION_WORDS = frozenset({
    "not", "no", "never", "neither", "nor", "without", "except", "excluding", "unless",
    "cannot", "can't", "cant", "won't", "wont", "don't", "dont", "doesn't", "doesnt",
    "didn't", "didnt", "isn't", "isnt", "aren't", "arent", "wasn't", "wasnt", "weren't", "werent",
    "shouldn't", "wouldn't", "couldn't", "nahi", "nahin", "mat", "bina",
})

_NON_ENTITY_CAP_STARTS = frozenset({
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "do", "does", "did", "can", "could", "will", "would",
    "should", "may", "might", "has", "have", "had", "compare", "list", "show", "tell",
    "give", "explain", "describe", "under", "follow", "output", "follow-up", "kya", "kitni", "kitne",
    "during", "for", "from", "before", "after", "between", "in", "on", "at", "by", "about",
    "please", "name", "state", "find", "check", "verify",
})

_DISCRIMINATOR_NOUNS = {
    "employee": "employee", "employees": "employee",
    "contractor": "contractor", "contractors": "contractor",
    "intern": "intern", "interns": "intern",
    "manager": "manager", "managers": "manager",
    "parental": "parental", "maternity": "maternity", "paternity": "paternity",
    "bereavement": "bereavement", "sick": "sick", "annual": "annual", "wellness": "wellness",
    "database": "database", "backup": "backup", "backups": "backup",
    "production": "production", "internal": "internal", "external": "external",
    "enterprise": "enterprise", "standard": "standard",
    "weekend": "weekend", "weekends": "weekend", "weekday": "weekday",
    "domestic": "domestic", "international": "international",
    "probation": "probation", "severance": "severance", "stipend": "stipend",
    "flight": "flight", "hotel": "hotel",
}

_HINGLISH_MARKERS = frozenset({
    "kya", "kitni", "kitne", "kaun", "kaunse", "uski", "uska", "uske",
    "milti", "milta", "hai", "hain", "mein", "nahi", "nahin", "chhutti",
    "saal", "din", "liye", "aur",
})


class CacheConfig(BaseModel):
    mode: str = "hardened"  # hardened | legacy
    enabled: bool = True
    threshold: float = 0.88
    threshold_calibration: str = CACHE_THRESHOLD_CALIBRATION_DEFAULT
    exact_match_first: bool = True
    entity_guard_enabled: bool = True
    bypass_exact_route: bool = True
    bypass_structured_route: bool = True
    bypass_identifier_queries: bool = True
    ttl_seconds: int = 86400
    allow_cache_insufficient_evidence: bool = False


def resolve_cache_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[CacheConfig] = None,
) -> CacheConfig:
    """Resolve CacheConfig from explicit override, eval variant, PipelineConfig.spec, or defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_legacy_baseline = False
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("cache"), dict):
            raw.update(spec["cache"])
        if getattr(pipeline_cfg, "kind", None) == "baseline" and "cache" not in spec:
            is_legacy_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("cache"), dict):
            raw.update(variant["cache"])
        for k in (
            "cache_mode",
            "cache_threshold",
            "cache_enabled",
            "entity_guard_enabled",
            "bypass_exact_route",
            "bypass_identifier_queries",
            "exact_match_first",
            "ttl_seconds",
        ):
            if k in variant:
                mapped = {
                    "cache_mode": "mode",
                    "cache_threshold": "threshold",
                    "cache_enabled": "enabled",
                }.get(k, k)
                raw[mapped] = variant[k]

    if is_legacy_baseline and not raw:
        return CacheConfig(
            mode="legacy",
            threshold=0.96,
            threshold_calibration="unmeasured_default",
            exact_match_first=False,
            entity_guard_enabled=False,
            bypass_exact_route=False,
            bypass_identifier_queries=False,
            ttl_seconds=0,
        )

    eff_mode = str(raw.get("mode", getattr(config, "CACHE_MODE", "hardened"))).strip().lower()
    if eff_mode == "legacy":
        return CacheConfig(
            mode="legacy",
            enabled=bool(raw.get("enabled", True)),
            threshold=float(raw.get("threshold", 0.96)),
            threshold_calibration=str(raw.get("threshold_calibration", "unmeasured_default")),
            exact_match_first=bool(raw.get("exact_match_first", False)),
            entity_guard_enabled=bool(raw.get("entity_guard_enabled", False)),
            bypass_exact_route=bool(raw.get("bypass_exact_route", False)),
            bypass_structured_route=bool(raw.get("bypass_structured_route", True)),
            bypass_identifier_queries=bool(raw.get("bypass_identifier_queries", False)),
            ttl_seconds=int(raw.get("ttl_seconds", 0)),
            allow_cache_insufficient_evidence=bool(raw.get("allow_cache_insufficient_evidence", False)),
        )

    return CacheConfig(
        mode="hardened",
        enabled=bool(raw.get("enabled", True)),
        threshold=float(raw.get("threshold", getattr(config, "SEMANTIC_CACHE_THRESHOLD", 0.96))),
        threshold_calibration=str(raw.get("threshold_calibration", CACHE_THRESHOLD_CALIBRATION_DEFAULT)),
        exact_match_first=bool(raw.get("exact_match_first", getattr(config, "CACHE_EXACT_MATCH_FIRST", True))),
        entity_guard_enabled=bool(raw.get("entity_guard_enabled", getattr(config, "CACHE_ENTITY_GUARD", True))),
        bypass_exact_route=bool(raw.get("bypass_exact_route", getattr(config, "CACHE_BYPASS_EXACT_ROUTE", True))),
        bypass_structured_route=bool(raw.get("bypass_structured_route", True)),
        bypass_identifier_queries=bool(raw.get("bypass_identifier_queries", getattr(config, "CACHE_BYPASS_IDENTIFIER_QUERIES", True))),
        ttl_seconds=max(0, int(raw.get("ttl_seconds", getattr(config, "CACHE_TTL_SECONDS", 86400)))),
        allow_cache_insufficient_evidence=bool(raw.get("allow_cache_insufficient_evidence", False)),
    )


def normalize_query_text(text: str) -> str:
    """Normalize query text for exact-match Tier 1 lookup."""
    norm = unicodedata.normalize("NFKC", (text or "")).strip().lower()
    norm = re.sub(r"\s+", " ", norm)
    norm = norm.rstrip(" ?!.")
    return norm


def detect_answer_language(text: str) -> str:
    """Detect coarse answer language (`hi`, `hinglish`, `en`) to isolate cache hits by language."""
    if not text:
        return "en"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if len(words & _HINGLISH_MARKERS) >= 2:
        return "hinglish"
    return "en"


def has_identifiers(text: str) -> bool:
    """Return True if query contains explicit record/policy/ticket identifiers (e.g. EMP-101, HR-LV-2024)."""
    if not text:
        return False
    return bool(_STRICT_IDENTIFIER_RE.search(text))


def extract_query_signature(text: str) -> Dict[str, List[str]]:
    """
    Extract normalized identifiers, numbers, dates, negation markers, and discriminating
    entities for semantic cache safety checks.
    """
    if not text:
        return {"identifiers": [], "numbers": [], "dates": [], "negations": [], "entities": []}

    raw = unicodedata.normalize("NFKC", text)

    # 1. Alphanumeric identifiers & tier/version codes (EMP-101, Tier-1, P1, Q2, v4.2)
    identifiers = sorted({m.group(0).lower() for m in _GUARD_TOKEN_RE.finditer(raw)})

    # 2. Dates / years / quarters
    dates = sorted({re.sub(r"\s+", "", m.group(0).lower()) for m in _DATE_RE.finditer(raw)})

    # 3. Standalone numeric tokens (commas stripped)
    masked = _GUARD_TOKEN_RE.sub(" ", raw)
    numbers = sorted({m.group(0).replace(",", "").lower() for m in _NUMBER_RE.finditer(masked)})

    # 4. Negation markers
    toks_lower = re.findall(r"[a-z'\u0900-\u097f]+", raw.lower())
    negations = sorted({t for t in toks_lower if t in _NEGATION_WORDS})

    # 5. Discriminating entities (mid-sentence/proper capitalized terms + role/subject group nouns)
    entities = set()
    for m in re.finditer(r"\b[A-Z][A-Za-z0-9_-]{1,}\b", raw):
        tok = m.group(0)
        tl = tok.lower()
        if tl in _NON_ENTITY_CAP_STARTS:
            continue
        if tl in identifiers:
            continue
        # Ignore ordinary English sentence-start titlecase (m.start() == 0) unless ALL-CAPS acronym (HR, SLA, API)
        if m.start() == 0 and not tok.isupper():
            continue
        entities.add(_DISCRIMINATOR_NOUNS.get(tl, tl))

    for t in toks_lower:
        if t in _DISCRIMINATOR_NOUNS:
            entities.add(_DISCRIMINATOR_NOUNS[t])

    return {
        "identifiers": identifiers,
        "numbers": numbers,
        "dates": dates,
        "negations": negations,
        "entities": sorted(entities),
    }


def signatures_compatible(sig_a: Dict[str, Any], sig_b: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Return (True, 'guard_pass') iff all extracted identifiers, numbers, dates, negation markers,
    and discriminating entities match identically between query and cached entry.
    """
    mismatches = []
    for field in ("identifiers", "numbers", "dates", "negations", "entities"):
        sa = set(sig_a.get(field) or [])
        sb = set(sig_b.get(field) or [])
        if sa != sb:
            mismatches.append(field)
    if mismatches:
        return False, "guard_mismatch:" + ",".join(mismatches)
    return True, "guard_pass"


def build_cache_scope_hash(
    tenant_id: Optional[int],
    source_ids: Optional[List[int]],
    scope: Any = None,
) -> str:
    """Build deterministic hash covering tenant_id, sorted source_ids, and full access scope."""
    payload = {
        "tenant_id": int(tenant_id or 0),
        "source_ids": sorted(int(s) for s in (source_ids or [])),
        "space_ids": sorted(int(x) for x in (getattr(scope, "space_ids", None) or [])) if scope is not None else [],
        "user_sub": getattr(scope, "user_sub", None) if scope is not None else None,
        "space_id": getattr(scope, "space_id", None) if scope is not None else None,
        "assistant_id": getattr(scope, "assistant_id", None) if scope is not None else None,
        "api_key_id": getattr(scope, "api_key_id", None) if scope is not None else None,
        "user_id": getattr(scope, "user_id", None) if scope is not None else None,
        "scope_mode": getattr(scope, "scope_mode", None) if scope is not None else None,
    }
    encoded = "|".join(f"{k}={payload[k]}" for k in sorted(payload.keys()))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:32]


def build_kb_version_key(
    db: Session,
    source_ids: Optional[List[int]],
    run_ids: Optional[List[int]] = None,
) -> str:
    """
    Build unified KB version key binding BOTH SourceVersions and completed IndexRuns
    for every source in scope so any source update/rechunk/cleaning/delete invalidates cache keys.
    """
    sids = sorted(int(s) for s in (source_ids or []))
    if not sids:
        return "none"
    from db import IndexRun, SourceVersion, CleaningProposal

    sv_rows = (
        db.query(SourceVersion.source_id, SourceVersion.version_no, SourceVersion.id)
        .filter(SourceVersion.source_id.in_(sids))
        .order_by(SourceVersion.version_no.desc(), SourceVersion.id.desc())
        .all()
    )
    sv_latest: Dict[int, Tuple[int, int]] = {}
    sv_counts: Dict[int, int] = {}
    for sid, vno, svid in sv_rows:
        sv_counts[sid] = sv_counts.get(sid, 0) + 1
        if sid not in sv_latest:
            sv_latest[sid] = (int(vno), int(svid))

    # Map latest completed IndexRun per source (or pinned run_ids when supplied)
    ir_query = db.query(IndexRun.source_id, IndexRun.id).filter(
        IndexRun.source_id.in_(sids),
        IndexRun.status == "completed",
    )
    if run_ids:
        ir_query = ir_query.filter(IndexRun.id.in_(list(run_ids)))
    ir_rows = ir_query.order_by(IndexRun.id.desc()).all()
    ir_latest: Dict[int, int] = {}
    for sid, rid in ir_rows:
        if sid not in ir_latest:
            ir_latest[sid] = int(rid)

    # Track approved/applied cleaning counts so cleaning approvals alter version key immediately
    cp_rows = (
        db.query(CleaningProposal.source_id, CleaningProposal.id)
        .filter(
            CleaningProposal.source_id.in_(sids),
            CleaningProposal.status.in_(["approved", "applied"]),
        )
        .all()
    )
    cp_counts: Dict[int, int] = {}
    for sid, _ in cp_rows:
        cp_counts[sid] = cp_counts.get(sid, 0) + 1

    parts = []
    for sid in sids:
        vno, svid = sv_latest.get(sid, (0, 0))
        cnt = sv_counts.get(sid, 0)
        rid = ir_latest.get(sid, 0)
        cp_cnt = cp_counts.get(sid, 0)
        parts.append(f"{sid}:sv{vno}.{svid}x{cnt}:r{rid}:c{cp_cnt}")
    return "|".join(parts)


def build_pipeline_config_version(
    pipeline_cfg: Any = None,
    gate_cfg: Any = None,
    ctx_cfg: Any = None,
    cache_cfg: Optional[CacheConfig] = None,
) -> str:
    """Compute a compact pipeline configuration version string for cache isolation."""
    if pipeline_cfg is not None:
        pc_id = getattr(pipeline_cfg, "id", None)
        pc_hash = getattr(pipeline_cfg, "spec_hash", None) or "nospec"
        return f"pc{pc_id}:{str(pc_hash)[:12]}"
    g_mode = getattr(gate_cfg, "mode", "calibrated") if gate_cfg is not None else "calibrated"
    c_ver = getattr(ctx_cfg, "chunker_version", "chunker-v2-tok") if ctx_cfg is not None else "chunker-v2-tok"
    ca_mode = cache_cfg.mode if cache_cfg is not None else "hardened"
    return f"default:{g_mode}:{c_ver}:{ca_mode}"


def _cosine_sim(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(y) * float(y) for y in b))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def lookup_semantic_cache_h4(
    db: Session,
    *,
    tenant_id: Optional[int],
    scope_key: str,
    scope_hash: str,
    kb_version: str,
    pipeline_config_version: str,
    answer_language: str,
    question: str,
    embedder: Any,
    source_ids: List[int],
    cache_cfg: CacheConfig,
    route_name: Optional[str] = None,
    legacy_idx_key: Optional[str] = None,
    trace_meta: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, Optional[List[float]]]:
    """
    Perform scoped, TTL-checked, two-tier cache lookup:
    - Tier 0: Bypass checks (exact route, structured route, identifier queries).
    - Tier 1: Exact normalized string match.
    - Tier 2: Semantic cosine match >= threshold + entity/number/date/negation/identifier guard.
    """
    from db import SemanticCacheEntry

    eff_key = legacy_idx_key if cache_cfg.mode == "legacy" else f"{scope_hash[:12]}|{kb_version}|{pipeline_config_version}|{answer_language}"
    if not cache_cfg.enabled:
        if trace_meta is not None:
            trace_meta.update({"hit": False, "score": None, "key": eff_key, "tier": "bypassed", "reason": "cache_disabled", "guard": None})
        return None, None

    eff_route = (route_name or "").lower()
    if cache_cfg.bypass_structured_route and eff_route == "structured":
        if trace_meta is not None:
            trace_meta.update({"hit": False, "score": None, "key": eff_key, "tier": "bypassed", "reason": "structured_route", "guard": None})
        return None, None

    if cache_cfg.bypass_exact_route and eff_route == "exact":
        if trace_meta is not None:
            trace_meta.update({"hit": False, "score": None, "key": eff_key, "tier": "bypassed", "reason": "exact_route", "guard": None})
        return None, None

    if cache_cfg.bypass_identifier_queries and has_identifiers(question):
        if trace_meta is not None:
            trace_meta.update({"hit": False, "score": None, "key": eff_key, "tier": "bypassed", "reason": "identifier_present", "guard": None})
        return None, None

    try:
        if cache_cfg.mode == "legacy":
            idx_key = legacy_idx_key or "none"
            if trace_meta is not None:
                trace_meta.update({"hit": False, "score": None, "key": idx_key, "threshold": cache_cfg.threshold, "tier": "semantic", "guard": "disabled"})
            rows = (
                db.query(SemanticCacheEntry)
                .filter(
                    SemanticCacheEntry.tenant_id == tenant_id,
                    SemanticCacheEntry.scope_key == scope_key,
                    SemanticCacheEntry.index_version_key == idx_key,
                )
                .order_by(SemanticCacheEntry.id.desc())
                .limit(100)
                .all()
            )
            if not rows:
                return None, None
            q_vec = embedder.embed_query(question)
            best_row = None
            best_sim = 0.0
            best_any = 0.0
            for r in rows:
                sim = _cosine_sim(q_vec, r.question_embedding or [])
                if sim > best_any:
                    best_any = sim
                if sim >= cache_cfg.threshold and sim > best_sim:
                    best_sim = sim
                    best_row = r
            if trace_meta is not None:
                trace_meta.update({"hit": best_row is not None, "score": round(best_any, 4), "matched_id": best_row.id if best_row else None})
            return best_row, q_vec

        # Hardened H4 lookup
        norm_q = normalize_query_text(question)
        q_sig = extract_query_signature(question)
        now = datetime.utcnow()

        if trace_meta is not None:
            trace_meta.update({
                "hit": False,
                "score": None,
                "key": eff_key,
                "threshold": cache_cfg.threshold,
                "threshold_calibration": cache_cfg.threshold_calibration,
                "tier": "miss",
                "guard": "pending",
            })

        base_q = db.query(SemanticCacheEntry).filter(
            SemanticCacheEntry.tenant_id == tenant_id,
            SemanticCacheEntry.scope_hash == scope_hash,
            SemanticCacheEntry.kb_version == kb_version,
            SemanticCacheEntry.pipeline_config_version == pipeline_config_version,
            SemanticCacheEntry.answer_language == answer_language,
            SemanticCacheEntry.verified.is_(True),
        )
        rows = base_q.order_by(SemanticCacheEntry.id.desc()).limit(150).all()
        # Filter unexpired entries cleanly in Python as well (portable across SQLite/PG)
        active_rows = [r for r in rows if (r.expires_at is None or r.expires_at > now)]
        if not active_rows:
            if trace_meta is not None:
                trace_meta.update({"guard": "no_candidates"})
            return None, None

        # Tier 1: Exact normalized string match
        if cache_cfg.exact_match_first:
            for r in active_rows:
                r_norm = r.normalized_question or normalize_query_text(r.question)
                if r_norm == norm_q:
                    if cache_cfg.entity_guard_enabled:
                        r_sig = r.entity_signature if isinstance(r.entity_signature, dict) and r.entity_signature else extract_query_signature(r.question)
                        ok, g_reason = signatures_compatible(q_sig, r_sig)
                        if not ok:
                            continue
                    if trace_meta is not None:
                        trace_meta.update({"hit": True, "score": 1.0, "tier": "exact_match", "guard": "exact_match", "matched_id": r.id})
                    return r, None

        # Tier 2: Semantic similarity + entity/number/date/negation/identifier guard
        q_vec = embedder.embed_query(question)
        best_any_sim = 0.0
        guard_blocked_reason: Optional[str] = None
        best_guarded_row = None
        best_guarded_sim = 0.0

        # Check candidates sorted by highest cosine similarity
        scored = sorted(
            ((_cosine_sim(q_vec, r.question_embedding or []), r) for r in active_rows),
            key=lambda x: x[0],
            reverse=True,
        )
        for sim, r in scored:
            if sim > best_any_sim:
                best_any_sim = sim
            if sim < cache_cfg.threshold:
                break
            if cache_cfg.entity_guard_enabled:
                r_sig = r.entity_signature if isinstance(r.entity_signature, dict) and r.entity_signature else extract_query_signature(r.question)
                ok, g_reason = signatures_compatible(q_sig, r_sig)
                if not ok:
                    if guard_blocked_reason is None:
                        guard_blocked_reason = g_reason
                    continue
            best_guarded_row = r
            best_guarded_sim = sim
            break

        if best_guarded_row is not None:
            if trace_meta is not None:
                trace_meta.update({
                    "hit": True,
                    "score": round(best_guarded_sim, 4),
                    "tier": "semantic",
                    "guard": "guard_pass",
                    "matched_id": best_guarded_row.id,
                })
            return best_guarded_row, q_vec

        if trace_meta is not None:
            trace_meta.update({
                "hit": False,
                "score": round(best_any_sim, 4),
                "tier": "semantic",
                "guard": guard_blocked_reason or "below_threshold",
                "guard_blocked": guard_blocked_reason is not None,
            })
        return None, q_vec
    except Exception:
        return None, None


def store_semantic_cache_h4(
    db: Session,
    *,
    tenant_id: Optional[int],
    scope_key: str,
    scope_hash: str,
    kb_version: str,
    pipeline_config_version: str,
    answer_language: str,
    run_ids: List[int],
    question: str,
    q_vec: Optional[List[float]],
    embedder: Any,
    answer: str,
    citations: List[Dict[str, Any]],
    route: str,
    answer_type: str,
    cache_cfg: CacheConfig,
    verified: bool = True,
    gate_decision: str = "pass",
) -> bool:
    """
    Store verified answers only. Never caches weak_evidence, unverified answers, exact/structured routes,
    identifier queries, or insufficient_evidence (unless explicitly enabled in CacheConfig).
    Returns True if stored.
    """
    if not cache_cfg.enabled:
        return False
    if cache_cfg.mode == "hardened":
        if not verified:
            return False
        if gate_decision == "weak_evidence":
            return False
        if gate_decision == "insufficient_evidence" and not cache_cfg.allow_cache_insufficient_evidence:
            return False
        if cache_cfg.bypass_structured_route and (route or "").lower() == "structured":
            return False
        if cache_cfg.bypass_exact_route and (route or "").lower() == "exact":
            return False
        if cache_cfg.bypass_identifier_queries and has_identifiers(question):
            return False

    try:
        from db import SemanticCacheEntry, safe_json

        vec = q_vec if q_vec is not None else embedder.embed_query(question)
        idx_key = kb_version if cache_cfg.mode == "hardened" else (",".join(str(r) for r in sorted(run_ids or [])) or "none")
        expires_at = (
            datetime.utcnow() + timedelta(seconds=cache_cfg.ttl_seconds)
            if cache_cfg.ttl_seconds > 0
            else None
        )
        entry = SemanticCacheEntry(
            tenant_id=tenant_id,
            scope_key=scope_key,
            index_version_key=idx_key,
            normalized_question=normalize_query_text(question),
            scope_hash=scope_hash,
            kb_version=kb_version,
            pipeline_config_version=pipeline_config_version,
            answer_language=answer_language,
            verified=bool(verified),
            entity_signature=safe_json(extract_query_signature(question)),
            expires_at=expires_at,
            question=question,
            question_embedding=vec,
            answer=answer,
            citations=safe_json(citations),
            route=route,
            answer_type=answer_type,
        )
        db.add(entry)
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False


def invalidate_semantic_cache(
    db: Session,
    *,
    tenant_id: Optional[int] = None,
    source_id: Optional[int] = None,
    pipeline_config_id: Optional[int] = None,
) -> int:
    """
    Invalidate affected semantic cache entries upon Source/SourceVersion/cleaning/PipelineConfig changes.
    Returns count of deleted cache entries.
    """
    if db is None:
        return 0
    try:
        from db import SemanticCacheEntry

        q = db.query(SemanticCacheEntry)
        if tenant_id is not None:
            q = q.filter(SemanticCacheEntry.tenant_id == tenant_id)
        if pipeline_config_id is not None:
            q = q.filter(SemanticCacheEntry.pipeline_config_version.like(f"pc{int(pipeline_config_id)}:%"))
        rows = q.all()
        deleted = 0
        sid_str = str(source_id) if source_id is not None else None
        for r in rows:
            if sid_str is not None:
                # Match either comma-separated scope_key ("1,2") or kb_version ("1:sv...|2:sv...")
                s_parts = set((r.scope_key or "").split(","))
                kb_parts = {seg.split(":")[0] for seg in (r.kb_version or "").split("|") if seg}
                if sid_str not in s_parts and sid_str not in kb_parts:
                    continue
            db.delete(r)
            deleted += 1
        if deleted:
            db.commit()
        return deleted
    except Exception:
        db.rollback()
        return 0
