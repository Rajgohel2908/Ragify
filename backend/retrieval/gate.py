"""
retrieval/gate.py — Phase H2 Calibrated Three-Tier Evidence Gate (F2).

Replaces rank-only RRF gating with non-rank retrieval quality signals evaluated on
their native scales:
- top_rerank (cross-encoder sigmoid confidence, 0..1)
- rerank_margin (top1_rerank - top2_rerank)
- top_dense (embedding cosine similarity)
- top_bm25 (BM25 lexical relevance score)
- key_term_coverage (fraction of query content terms found in top-k chunks)

Outputs one of three explicit decisions:
- "pass"
- "weak_evidence" (answer with visible uncertainty note + stricter verification)
- "insufficient_evidence" (no LLM call; informative searched vs missing summary)

Default thresholds are derived from the measured Phase H2 dev calibration sweep
(backend/evaluation/reports/h2_calibration_report.json) and can be overridden or
toggled back to legacy behaviour via PipelineConfig for A/B comparison.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel

import config

GATE_STOPWORDS = frozenset({
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "am", "be", "been", "being", "do", "does", "did",
    "has", "have", "had", "can", "could", "will", "would", "shall", "should", "may", "might",
    "the", "and", "for", "with", "that", "this", "these", "those", "from", "into", "about",
    "there", "their", "they", "them", "its", "per", "under", "all", "any", "not", "but",
    "of", "in", "on", "at", "to", "by", "as", "or", "an",
    "current", "selected", "active", "pdf", "doc", "docs", "ppt", "pptx",
    "unit", "chapter", "attached", "provided", "given", "above", "below",
    "written", "says", "say", "everything", "page", "pages",
    "compare", "between", "both", "many", "much", "also", "please", "tell", "give",
    "main", "takeaway", "takeaways", "summary", "summarize", "summarise", "overview",
    "topic", "topics", "file", "files", "document", "documents", "uploaded", "table", "tables",
    "try", "tries", "trying", "explain", "explaining", "describe", "short", "brief",
    "detail", "details", "info", "information", "across", "content", "contents",
    "list", "show", "name", "me", "my", "we", "our", "us", "you", "your",
    "ka", "ki", "ke", "ko", "me", "mein", "hai", "hain", "kya", "kitni", "kitne", "kaun",
    "kaunse", "par", "uski", "uska", "uske", "aur", "liye", "ek", "saal", "din",
})

GATE_CALIBRATION_PROVENANCE = "h2_calibration_report.json (mmarco-mMiniLMv2-L12-H384-v1, dev n=92)"


class GateConfig(BaseModel):
    mode: str = "calibrated"  # calibrated | legacy
    rerank_all_routes: bool = True
    candidates_n: int = 30
    reranker_model: Optional[str] = None
    rerank_fail: float = 0.05
    rerank_weak: float = 0.50
    high_rerank_override: float = 0.70
    coverage_fail: float = 0.25
    coverage_weak: float = 0.50
    dense_fail: float = 0.20
    dense_weak: float = 0.35
    margin_weak: float = 0.02
    min_bm25: float = 0.50
    calibration_source: str = GATE_CALIBRATION_PROVENANCE


def resolve_gate_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[GateConfig] = None,
) -> GateConfig:
    """Resolve H2 GateConfig from explicit override, eval variant, PipelineConfig.spec, or defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_legacy_baseline = False
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("gate"), dict):
            raw.update(spec["gate"])
        if isinstance(spec.get("retrieval"), dict):
            for k in ("rerank_all_routes", "candidates_n", "reranker_model"):
                if k in spec["retrieval"]:
                    raw[k] = spec["retrieval"][k]
        if (
            getattr(pipeline_cfg, "kind", None) == "baseline"
            and "gate" not in spec
            and "retrieval" not in spec
        ):
            is_legacy_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("gate"), dict):
            raw.update(variant["gate"])
        if isinstance(variant.get("retrieval"), dict):
            raw.update(variant["retrieval"])
        for k in ("gate_mode", "rerank_all_routes", "candidates_n", "reranker_model"):
            if k in variant:
                raw["mode" if k == "gate_mode" else k] = variant[k]
        # Legacy eval variants passing use_rerank=False explicitly opt out unless overridden
        if variant.get("use_rerank") is False and "rerank_all_routes" not in raw:
            raw["rerank_all_routes"] = False
            if "mode" not in raw:
                raw["mode"] = "legacy"

    if is_legacy_baseline and not raw:
        return GateConfig(
            mode="legacy",
            rerank_all_routes=False,
            candidates_n=20,
            reranker_model=config.RERANK_MODEL,
            calibration_source="legacy_baseline",
        )

    custom_thresholds = any(
        k in raw for k in (
            "rerank_fail", "rerank_weak", "coverage_fail", "coverage_weak",
            "dense_fail", "dense_weak", "margin_weak",
        )
    )
    default_cal = "unmeasured_default" if custom_thresholds and "calibration_source" not in raw else GATE_CALIBRATION_PROVENANCE

    return GateConfig(
        mode=str(raw.get("mode", config.GATE_MODE)).strip().lower(),
        rerank_all_routes=bool(raw.get("rerank_all_routes", config.RERANK_ALL_ROUTES)),
        candidates_n=max(5, int(raw.get("candidates_n", config.CANDIDATES_N))),
        reranker_model=raw.get("reranker_model", config.RERANK_MODEL) or None,
        rerank_fail=float(raw.get("rerank_fail", config.GATE_RERANK_FAIL_THRESHOLD)),
        rerank_weak=float(raw.get("rerank_weak", config.GATE_RERANK_WEAK_THRESHOLD)),
        high_rerank_override=float(raw.get("high_rerank_override", config.GATE_HIGH_RERANK_OVERRIDE)),
        coverage_fail=float(raw.get("coverage_fail", config.GATE_COVERAGE_FAIL_THRESHOLD)),
        coverage_weak=float(raw.get("coverage_weak", config.GATE_COVERAGE_WEAK_THRESHOLD)),
        dense_fail=float(raw.get("dense_fail", config.GATE_DENSE_FAIL_THRESHOLD)),
        dense_weak=float(raw.get("dense_weak", config.GATE_DENSE_WEAK_THRESHOLD)),
        margin_weak=float(raw.get("margin_weak", config.GATE_MARGIN_WEAK_THRESHOLD)),
        min_bm25=float(raw.get("min_bm25", config.MIN_BM25)),
        calibration_source=str(raw.get("calibration_source", default_cal)),
    )


def compute_query_term_coverage(
    question: Optional[str],
    chunks: List[Dict[str, Any]],
    top_k: int = 5,
) -> Tuple[float, List[str], List[str]]:
    """
    Compute fraction of meaningful query key terms present in top-k chunk contents.
    Returns (coverage, matched_terms, missing_terms).
    """
    if not question or not question.strip():
        return 1.0, [], []
    toks = re.findall(r"[a-zA-Z0-9\u0900-\u097f_-]+", question.lower())
    key_terms: List[str] = []
    seen = set()
    for t in toks:
        t_clean = t.strip("_-")
        if len(t_clean) < 2 or t_clean in GATE_STOPWORDS:
            continue
        if t_clean not in seen:
            seen.add(t_clean)
            key_terms.append(t_clean)

    if not key_terms:
        return (1.0 if chunks else 0.0), [], []
    if not chunks:
        return 0.0, [], key_terms

    combined = " \n ".join((c.get("content") or "").lower() for c in chunks[:top_k])
    combined_words = set(re.findall(r"[a-zA-Z0-9\u0900-\u097f_-]+", combined))

    matched: List[str] = []
    missing: List[str] = []
    for kt in key_terms:
        if kt in combined or kt in combined_words:
            matched.append(kt)
        elif len(kt) >= 5 and any(kt[:5] in cw for cw in combined_words if len(cw) >= 5):
            matched.append(kt)
        else:
            missing.append(kt)

    return round(len(matched) / len(key_terms), 4), matched, missing


def extract_gate_signals(
    strategy: str,
    candidates: List[Dict[str, Any]],
    question: Optional[str] = None,
    top_k: int = 5,
    context_config: Any = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Extract non-rank retrieval signals per native scale (rerank logit, dense cosine,
    BM25 score, top-1 minus top-2 margin, and query key-term lexical coverage).
    Excludes any context_only neighbor chunks and never conflates RRF rank scores with
    cosine or cross-encoder scales.
    Applies provenance trust weighting when low-trust OCR/VLM-caption chunks dominate.
    """
    from retrieval.context import get_chunk_origin_info, resolve_context_config

    ctx_cfg = context_config if context_config is not None else resolve_context_config()
    primary_candidates = [c for c in (candidates or []) if not c.get("context_only")]
    rerank_scores: List[float] = []
    dense_scores: List[float] = []
    bm25_scores: List[float] = []
    eval_cands = primary_candidates[:top_k]

    for c in eval_cands:
        sig = c.get("signals") or {}
        if strategy == "dense":
            d_val = sig.get("dense_score", c.get("score"))
            if d_val is not None:
                dense_scores.append(float(d_val))
        elif strategy == "lexical":
            l_val = sig.get("lexical_score", c.get("score"))
            if l_val is not None:
                bm25_scores.append(float(l_val))
        else:
            if sig.get("rerank_score") is not None:
                rerank_scores.append(float(sig["rerank_score"]))
            elif strategy == "hybrid_rerank" and c.get("score") is not None:
                rerank_scores.append(float(c["score"]))
            if sig.get("dense_score") is not None:
                dense_scores.append(float(sig["dense_score"]))
            if sig.get("lexical_score") is not None:
                bm25_scores.append(float(sig["lexical_score"]))

    rerank_sorted = sorted(rerank_scores, reverse=True)
    dense_sorted = sorted(dense_scores, reverse=True)
    bm25_sorted = sorted(bm25_scores, reverse=True)

    top_rerank = rerank_sorted[0] if rerank_sorted else None
    top2_rerank = rerank_sorted[1] if len(rerank_sorted) >= 2 else None
    rerank_margin = (
        round(rerank_sorted[0] - rerank_sorted[1], 4)
        if len(rerank_sorted) >= 2
        else (round(top_rerank, 4) if top_rerank is not None else None)
    )

    top_dense = dense_sorted[0] if dense_sorted else None
    top2_dense = dense_sorted[1] if len(dense_sorted) >= 2 else None
    dense_margin = (
        round(dense_sorted[0] - dense_sorted[1], 4)
        if len(dense_sorted) >= 2
        else (round(top_dense, 4) if top_dense is not None else None)
    )

    top_bm25 = bm25_sorted[0] if bm25_sorted else None
    cov, matched_terms, missing_terms = compute_query_term_coverage(question, primary_candidates, top_k=top_k)

    # Phase H3: Provenance weighting (OCR low-confidence / VLM captions)
    origin_infos = [get_chunk_origin_info(c) for c in eval_cands] if eval_cands else []
    top_origin_info = origin_infos[0] if origin_infos else {"origin": "native_text", "confidence": None, "low_trust": False}
    all_low_trust = bool(origin_infos and all(oi["low_trust"] for oi in origin_infos))
    low_trust_weighted = bool(ctx_cfg.provenance_gate_weighting and top_origin_info["low_trust"])
    trust_weight = float(ctx_cfg.low_trust_weight) if low_trust_weighted else 1.0

    raw_top_rerank = round(top_rerank, 4) if top_rerank is not None else None
    raw_top_dense = round(top_dense, 4) if top_dense is not None else None
    eff_top_rerank = round(top_rerank * trust_weight, 4) if top_rerank is not None else None
    eff_top_dense = round(top_dense * trust_weight, 4) if top_dense is not None else None

    signals_dict = {
        "top_rerank": eff_top_rerank,
        "raw_top_rerank": raw_top_rerank,
        "top2_rerank": round(top2_rerank, 4) if top2_rerank is not None else None,
        "rerank_margin": rerank_margin,
        "top_dense": eff_top_dense,
        "raw_top_dense": raw_top_dense,
        "top2_dense": round(top2_dense, 4) if top2_dense is not None else None,
        "dense_margin": dense_margin,
        "top_bm25": round(top_bm25, 4) if top_bm25 is not None else None,
        "key_term_coverage": cov,
        "matched_terms_count": len(matched_terms),
        "missing_terms": missing_terms,
        "top_origin": top_origin_info["origin"],
        "top_origin_confidence": top_origin_info["confidence"],
        "low_trust_top": top_origin_info["low_trust"],
        "low_trust_all": all_low_trust,
        "low_trust_weighted": low_trust_weighted,
        "low_trust_weight": trust_weight,
        "low_trust_calibration": getattr(ctx_cfg, "low_trust_weight_calibration", "unmeasured_default") if low_trust_weighted else None,
    }
    return signals_dict, missing_terms


def build_insufficient_evidence_detail(
    question: Optional[str],
    searched_sources: Optional[List[str]],
    missing_terms: List[str],
    reason_signal: str,
) -> str:
    """Build a transparent insufficient-evidence explanation stating what was searched and what was not found."""
    src_desc = (
        ", ".join(searched_sources[:8]) + (f" (+{len(searched_sources) - 8} more)" if len(searched_sources) > 8 else "")
        if searched_sources
        else "the selected workspace sources"
    )
    if missing_terms:
        missing_str = ", ".join(f"'{t}'" for t in missing_terms[:6])
        return (
            f"I searched {src_desc} and did not find sufficient grounded evidence matching key terms: "
            f"{missing_str} (gate signal: {reason_signal})."
        )
    q_preview = (question or "").strip()[:100]
    if q_preview:
        return (
            f"I searched {src_desc} for \"{q_preview}\" and did not find sufficient grounded evidence "
            f"meeting the confidence threshold (gate signal: {reason_signal})."
        )
    return f"I searched {src_desc} and did not find sufficient grounded evidence (gate signal: {reason_signal})."


def evaluate_calibrated_gate(
    strategy: str,
    candidates: List[Dict[str, Any]],
    *,
    question: Optional[str] = None,
    cfg: Optional[GateConfig] = None,
    min_score_override: Optional[float] = None,
    min_bm25_override: Optional[float] = None,
    min_rerank_override: Optional[float] = None,
    searched_sources: Optional[List[str]] = None,
    context_config: Any = None,
) -> Dict[str, Any]:
    """
    Evaluate non-rank calibrated 3-tier evidence gate (`pass` | `weak_evidence` | `insufficient_evidence`).
    Each retrieval strategy validates signals against its own calibrated score scale.
    """
    active_cfg = cfg or GateConfig()
    primary_candidates = [c for c in (candidates or []) if not c.get("context_only")]
    signals, missing_terms = extract_gate_signals(
        strategy,
        primary_candidates,
        question=question,
        top_k=min(15, max(5, len(primary_candidates))),
        context_config=context_config,
    )

    if not primary_candidates:
        msg = build_insufficient_evidence_detail(question, searched_sources, missing_terms, "no_candidates")
        return {
            "passed": False,
            "decision": "insufficient_evidence",
            "strategy": strategy,
            "signal": "no_candidates",
            "values": signals,
            "thresholds": {},
            "calibration": active_cfg.calibration_source,
            "searched_sources": searched_sources or [],
            "missing_terms": missing_terms,
            "message": msg,
        }

    top_rerank = signals["top_rerank"]
    rerank_margin = signals["rerank_margin"]
    top_dense = signals["top_dense"] if signals["top_dense"] is not None else 0.0
    top_bm25 = signals["top_bm25"] if signals["top_bm25"] is not None else 0.0
    cov = signals["key_term_coverage"]

    decision = "pass"
    sig_reason = "calibrated_pass"
    scale_thresholds: Dict[str, Any] = {}

    if strategy == "hybrid_rerank" and top_rerank is not None:
        rr_fail = min_rerank_override if min_rerank_override is not None else active_cfg.rerank_fail
        rr_weak = max(rr_fail, active_cfg.rerank_weak)
        dense_fail = active_cfg.dense_fail
        dense_weak = active_cfg.dense_weak
        scale_thresholds = {
            "scale": "cross_encoder_sigmoid_plus_cosine_plus_coverage",
            "rerank_fail": rr_fail,
            "rerank_weak": rr_weak,
            "high_rerank_override": active_cfg.high_rerank_override,
            "coverage_fail": active_cfg.coverage_fail,
            "coverage_weak": active_cfg.coverage_weak,
            "dense_fail": dense_fail,
            "dense_weak": dense_weak,
            "margin_weak": active_cfg.margin_weak,
        }

        if top_rerank < rr_fail:
            decision = "insufficient_evidence"
            sig_reason = "low_rerank_score"
        elif cov < active_cfg.coverage_fail:
            decision = "insufficient_evidence"
            sig_reason = "low_key_term_coverage"
        elif signals["top_dense"] is not None and top_dense < dense_fail and top_rerank < active_cfg.high_rerank_override:
            decision = "insufficient_evidence"
            sig_reason = "low_dense_and_rerank"
        elif top_rerank < rr_weak:
            decision = "weak_evidence"
            sig_reason = "borderline_rerank_score"
        elif cov < active_cfg.coverage_weak:
            decision = "weak_evidence"
            sig_reason = "partial_key_term_coverage"
        elif rerank_margin is not None and rerank_margin < active_cfg.margin_weak and top_rerank < 0.85:
            decision = "weak_evidence"
            sig_reason = "narrow_rerank_margin"
        elif signals["top_dense"] is not None and top_dense < dense_weak and top_rerank < active_cfg.high_rerank_override:
            decision = "weak_evidence"
            sig_reason = "borderline_dense_cosine"

    elif strategy == "hybrid":
        dense_fail = min_score_override if min_score_override is not None else active_cfg.dense_fail
        bm25_fail = min_bm25_override if min_bm25_override is not None else active_cfg.min_bm25
        scale_thresholds = {
            "scale": "dense_cosine_plus_bm25_plus_coverage",
            "dense_fail": dense_fail,
            "dense_weak": active_cfg.dense_weak,
            "bm25_fail": bm25_fail,
            "coverage_fail": active_cfg.coverage_fail,
            "coverage_weak": active_cfg.coverage_weak,
        }
        # When all query key terms match (cov >= 1.0) and both dense & lexical signals are
        # non-trivial (e.g., short broad queries like "tell me about seminar" without reranker),
        # treat as borderline weak_evidence so strict grounded generation can still answer.
        broad_term_hit = (
            (min_score_override is None or min_score_override <= max(active_cfg.dense_fail, 0.30))
            and (min_bm25_override is None or min_bm25_override <= active_cfg.min_bm25)
            and cov >= 1.0
            and top_bm25 >= 0.25
            and top_dense >= 0.22
        )
        if top_dense < dense_fail and top_bm25 < bm25_fail and not broad_term_hit:
            decision = "insufficient_evidence"
            sig_reason = "low_dense_and_bm25"
        elif cov < active_cfg.coverage_fail and top_dense < 0.55:
            decision = "insufficient_evidence"
            sig_reason = "low_key_term_coverage"
        elif top_dense < active_cfg.dense_weak or cov < active_cfg.coverage_weak:
            decision = "weak_evidence"
            sig_reason = "borderline_hybrid_signals"

    elif strategy == "dense":
        dense_fail = min_score_override if min_score_override is not None else config.MIN_SCORE
        dense_weak = max(dense_fail, active_cfg.dense_weak)
        scale_thresholds = {
            "scale": "dense_cosine_plus_coverage",
            "dense_fail": dense_fail,
            "dense_weak": dense_weak,
            "coverage_weak": active_cfg.coverage_weak,
        }
        if top_dense < dense_fail:
            decision = "insufficient_evidence"
            sig_reason = "low_dense_cosine"
        elif (min_score_override is None or min_score_override > 0.0) and cov < active_cfg.coverage_fail and top_dense < 0.55:
            decision = "insufficient_evidence"
            sig_reason = "low_key_term_coverage"
        elif (min_score_override is None or min_score_override > 0.0) and (top_dense < dense_weak or cov < active_cfg.coverage_weak):
            decision = "weak_evidence"
            sig_reason = "borderline_dense_signals"

    elif strategy == "lexical":
        bm25_fail = min_bm25_override if min_bm25_override is not None else active_cfg.min_bm25
        scale_thresholds = {
            "scale": "bm25_plus_coverage",
            "bm25_fail": bm25_fail,
            "coverage_weak": active_cfg.coverage_weak,
        }
        if top_bm25 < bm25_fail:
            decision = "insufficient_evidence"
            sig_reason = "low_bm25"
        elif cov < active_cfg.coverage_weak:
            decision = "weak_evidence"
            sig_reason = "partial_key_term_coverage"
    else:
        raise ValueError(f"Unknown retrieval strategy: {strategy}")

    if decision == "pass" and signals.get("low_trust_weighted") and signals.get("low_trust_all"):
        decision = "weak_evidence"
        sig_reason = f"low_trust_origin_{signals.get('top_origin', 'unverified')}"

    passed = decision in ("pass", "weak_evidence")
    detail_msg = None
    if decision == "insufficient_evidence":
        detail_msg = build_insufficient_evidence_detail(question, searched_sources, missing_terms, sig_reason)
    elif decision == "weak_evidence":
        detail_msg = (
            "Limited evidence confidence ("
            + sig_reason
            + "): verified strictly against retrieved excerpts."
        )

    return {
        "passed": passed,
        "decision": decision,
        "strategy": strategy,
        "signal": sig_reason,
        "values": signals,
        "thresholds": scale_thresholds,
        "calibration": active_cfg.calibration_source,
        "searched_sources": searched_sources or [],
        "missing_terms": missing_terms,
        "message": detail_msg,
    }
