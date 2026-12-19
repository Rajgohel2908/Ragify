"""
routing/router.py — Deterministic query router (router-rules-v2, with v1 retained for A/B).

Decision priority (router-rules-v2):
1. out_of_scope: greetings/chitchat or explicit off-domain tasks with zero KB overlap -> strategy "none".
2. clarification_needed: ambiguous multi-source aggregation or ambiguous numeric column mapping -> strategy "none".
3. structured: aggregation_intent AND mappable AND filter_status != 'unmapped_filter'
   AND mapping_confidence >= threshold AND resolved single or multi-source target -> strategy "structured".
4. complex: comparison_intent or multi_part (including multi-entity comparisons) -> strategy "hybrid_rerank"
   (falls back to "hybrid" if cross-encoder unavailable).
5. exact: verified identifier_hits OR identifier_pattern_hits (filtered against generic stoplist) -> strategy "hybrid".
6. semantic: everything else -> strategy "hybrid".

Every decision records rules that fired and rules considered but rejected.
Legacy router-rules-v1 remains selectable via RouterConfig / PipelineConfig for paired A/B evaluation.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, ConfigDict, Field

import config
from routing.features import QueryFeatures

ROUTER_RULES_VERSION = "router-rules-v2"


class RouterConfig(BaseModel):
    rules_version: str = "router-rules-v2"  # router-rules-v2 | router-rules-v1
    mapping_confidence_threshold: float = 0.75
    mapping_confidence_calibration: str = "h6_router_ab_sweep_v1"
    escalation_enabled: bool = True
    multipart_decompose_enabled: bool = True
    multipart_max_subqueries: int = 4


def resolve_router_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[RouterConfig] = None,
) -> RouterConfig:
    """Resolve RouterConfig from explicit override, eval variant, PipelineConfig.spec, or defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_legacy_baseline = False
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("router"), dict):
            raw.update(spec["router"])
        if getattr(pipeline_cfg, "kind", None) == "baseline" and "router" not in spec:
            is_legacy_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("router"), dict):
            raw.update(variant["router"])
        for k in (
            "router_rules_version",
            "mapping_confidence_threshold",
            "escalation_enabled",
            "multipart_decompose_enabled",
            "multipart_max_subqueries",
        ):
            if k in variant:
                mapped = {"router_rules_version": "rules_version"}.get(k, k)
                raw[mapped] = variant[k]

    if is_legacy_baseline and not raw:
        return RouterConfig(
            rules_version="router-rules-v1",
            mapping_confidence_threshold=0.0,
            mapping_confidence_calibration="legacy_baseline",
            escalation_enabled=False,
            multipart_decompose_enabled=False,
        )

    eff_ver = str(raw.get("rules_version", getattr(config, "ROUTER_RULES_VERSION", ROUTER_RULES_VERSION))).strip()
    if eff_ver == "router-rules-v1":
        return RouterConfig(
            rules_version="router-rules-v1",
            mapping_confidence_threshold=float(raw.get("mapping_confidence_threshold", 0.0)),
            mapping_confidence_calibration=str(raw.get("mapping_confidence_calibration", "legacy_v1")),
            escalation_enabled=bool(raw.get("escalation_enabled", False)),
            multipart_decompose_enabled=bool(raw.get("multipart_decompose_enabled", False)),
            multipart_max_subqueries=int(raw.get("multipart_max_subqueries", getattr(config, "MULTIPART_MAX_SUBQUERIES", 4))),
        )

    eff_rules_ver = eff_ver if eff_ver in ("router-rules-v2", "router-rules-v3") else "router-rules-v2"
    return RouterConfig(
        rules_version=eff_rules_ver,
        mapping_confidence_threshold=float(raw.get("mapping_confidence_threshold", getattr(config, "ROUTER_MAPPING_CONFIDENCE_THRESHOLD", 0.75))),
        mapping_confidence_calibration=str(raw.get("mapping_confidence_calibration", "v6_router_ab_v1" if eff_rules_ver == "router-rules-v3" else "h6_router_ab_sweep_v1")),
        escalation_enabled=bool(raw.get("escalation_enabled", getattr(config, "ROUTE_ESCALATION_ENABLED", True))),
        multipart_decompose_enabled=bool(raw.get("multipart_decompose_enabled", getattr(config, "MULTIPART_DECOMPOSE_ENABLED", True))),
        multipart_max_subqueries=max(1, int(raw.get("multipart_max_subqueries", getattr(config, "MULTIPART_MAX_SUBQUERIES", 4)))),
    )


class RouteDecision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    route: str                 # "structured" | "exact" | "complex" | "semantic" | "out_of_scope" | "clarification_needed"
    strategy: str              # "structured" | "hybrid" | "hybrid_rerank" | "none"
    reasons: List[str] = Field(default_factory=list)
    signals: Dict[str, Any] = Field(default_factory=dict)
    fallbacks: List[str] = Field(default_factory=list)
    rules_version: str = ROUTER_RULES_VERSION
    escalated_from: Optional[str] = None


def decide_route(
    features: QueryFeatures,
    availability: Optional[Dict[str, Any]] = None,
    router_cfg: Optional[RouterConfig] = None,
) -> RouteDecision:
    """
    Pure deterministic route decider supporting router-rules-v3, router-rules-v2, and router-rules-v1 (A/B).
    """
    cfg = router_cfg or resolve_router_config()
    rules_ver = cfg.rules_version
    reasons: List[str] = []
    fallbacks: List[str] = []

    signals: Dict[str, Any] = {
        "aggregation_intent": features.aggregation_intent.model_dump() if features.aggregation_intent else None,
        "row_identity_request": features.row_identity_request,
        "identifier_candidates": features.identifier_candidates,
        "raw_identifier_candidates": features.raw_identifier_candidates,
        "identifier_hits": features.identifier_hits,
        "identifier_pattern_hits": features.identifier_pattern_hits,
        "comparison_intent": features.comparison_intent,
        "multi_part": features.multi_part,
        "group_by_hint": features.group_by_hint,
        "mapped_columns": [c.model_dump() for c in features.mapped_columns],
        "filter_values": [f.model_dump() for f in features.filter_values],
        "mappable": features.mappable,
        "mappable_reason": features.mappable_reason,
        "mapping_confidence": features.mapping_confidence,
        "filter_status": features.filter_status,
        "unresolved_filters": features.unresolved_filters,
        "target_source_id": features.target_source_id,
        "target_source_ids": features.target_source_ids,
        "is_multi_source": features.is_multi_source,
        "target_column": features.target_column,
        "out_of_scope_signal": features.out_of_scope_signal,
        "clarification_needed_signal": features.clarification_needed_signal,
        "point_lookup_signal": getattr(features, "point_lookup_signal", False),
    }

    if rules_ver == "router-rules-v1":
        return _decide_route_v1(features, availability, signals, reasons, fallbacks)

    # ── router-rules-v2 / router-rules-v3 ─────────────────────────────────────
    # 1) out_of_scope
    if features.out_of_scope_signal:
        reasons.append(f"rule_out_of_scope_fired: {features.out_of_scope_reason or 'off_domain'}")
        return RouteDecision(
            route="out_of_scope",
            strategy="none",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version=rules_ver,
        )
    reasons.append("rule_out_of_scope_rejected: domain_or_kb_overlap")

    # 2) clarification_needed (ambiguous multi-source aggregation or incompatible metric columns)
    if features.clarification_needed_signal and not features.mappable:
        reasons.append(f"rule_clarification_fired: {features.clarification_reason or 'ambiguous_structured_target'}")
        return RouteDecision(
            route="clarification_needed",
            strategy="none",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version=rules_ver,
        )

    # 3) structured (single-source OR multi-source SQL aggregation / list / corpus overview)
    conf_ok = features.mapping_confidence >= cfg.mapping_confidence_threshold
    filt_ok = features.filter_status != "unmapped_filter"
    is_overview = (features.aggregation_intent is not None and features.aggregation_intent.op == "overview")
    is_list = (features.aggregation_intent is not None and features.aggregation_intent.op == "list")
    has_target = (
        (features.target_source_id is not None)
        or (len(features.target_source_ids) >= 2)
        or is_overview
    )
    row_id_ok = (
        (not features.row_identity_request)
        or is_list
        or (features.row_identity_request and features.target_column is not None and not features.is_multi_source)
    )
    is_structured = (
        features.aggregation_intent is not None
        and features.mappable
        and filt_ok
        and conf_ok
        and has_target
        and row_id_ok
    )
    if is_structured:
        op = features.aggregation_intent.op
        if features.is_multi_source:
            reasons.append(
                f"rule_structured_fired: multi_source op='{op}', sources={features.target_source_ids}, "
                f"target_col='{features.target_column}', confidence={features.mapping_confidence:.2f}"
            )
        elif features.row_identity_request:
            reasons.append(
                f"rule_structured_fired: op='{op}', target_col='{features.target_column}', "
                f"template='top_n', top_n={features.top_n}, filters={len(features.filter_values)}, "
                f"source_id={features.target_source_id}"
            )
        else:
            reasons.append(
                f"rule_structured_fired: op='{op}', target_col='{features.target_column}', "
                f"group_by='{features.group_by_hint}', filters={len(features.filter_values)}, "
                f"source_id={features.target_source_id}"
            )
        return RouteDecision(
            route="structured",
            strategy="structured",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version=rules_ver,
        )
    else:
        if features.aggregation_intent is None:
            reasons.append("rule_structured_rejected: no_aggregation_intent")
        elif not filt_ok:
            reasons.append(f"rule_structured_rejected: unmapped_filter ({features.unresolved_filters})")
        elif features.mappable and not conf_ok:
            reasons.append(
                f"rule_structured_rejected: below_mapping_confidence ({features.mapping_confidence:.2f} < {cfg.mapping_confidence_threshold:.2f})"
            )
        elif features.mappable_reason.startswith("unmapped_terms"):
            reasons.append(f"rule_structured_rejected: {features.mappable_reason}")
        elif features.row_identity_request:
            reasons.append(f"rule_structured_rejected: {features.mappable_reason}")
        elif not features.mappable:
            reasons.append(f"rule_structured_rejected: not_mappable ({features.mappable_reason})")
        elif not has_target:
            reasons.append("rule_structured_rejected: no_structured_source_resolved")

    # 4) complex (BEFORE single-entity exact when comparing multiple IDs or multi-part clauses)
    has_complex = features.comparison_intent or features.multi_part
    if has_complex:
        cross_encoder_ok = availability.get("cross_encoder_available", True) if availability is not None else True
        if cross_encoder_ok:
            chosen_strat = "hybrid_rerank"
        else:
            chosen_strat = "hybrid"
            fallbacks.append("cross_encoder_unavailable: fallback from hybrid_rerank to hybrid")
        reasons.append(
            f"rule_complex_fired: comparison={features.comparison_intent}, "
            f"multi_part={features.multi_part} -> strategy {chosen_strat}"
        )
        return RouteDecision(
            route="complex",
            strategy=chosen_strat,
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version=rules_ver,
        )
    reasons.append("rule_complex_rejected: neither comparison nor multi_part query")

    # 5) exact (fires on verified KB identifier_hits, identifier_pattern_hits, or v3 point_lookup_signal)
    has_point_lookup = (rules_ver == "router-rules-v3") and bool(getattr(features, "point_lookup_signal", False))
    has_exact = (len(features.identifier_hits) > 0) or (len(features.identifier_pattern_hits) > 0) or has_point_lookup
    if has_exact:
        detail = (
            f"identifier_hits={features.identifier_hits}"
            if features.identifier_hits
            else (
                f"identifier_pattern_hits={features.identifier_pattern_hits}"
                if features.identifier_pattern_hits
                else "point_lookup_signal=True"
            )
        )
        reasons.append(f"rule_exact_fired: {detail} -> strategy hybrid")
        return RouteDecision(
            route="exact",
            strategy="hybrid",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version=rules_ver,
        )
    reasons.append("rule_exact_rejected: no_verified_identifier_hits_or_pattern_match")

    # 6) semantic
    reasons.append("rule_semantic_fired: default RAG retrieval path -> strategy hybrid")
    return RouteDecision(
        route="semantic",
        strategy="hybrid",
        reasons=reasons,
        signals=signals,
        fallbacks=fallbacks,
        rules_version=rules_ver,
    )


def _decide_route_v1(
    features: QueryFeatures,
    availability: Optional[Dict[str, Any]],
    signals: Dict[str, Any],
    reasons: List[str],
    fallbacks: List[str],
) -> RouteDecision:
    """Legacy router-rules-v1 retained for paired A/B evaluation."""
    is_structured = (
        features.aggregation_intent is not None
        and features.mappable
        and (not features.is_multi_source)
        and features.target_source_id is not None
        and (not features.row_identity_request or (features.row_identity_request and features.target_column is not None))
    )
    if is_structured:
        op = features.aggregation_intent.op
        if features.row_identity_request:
            reasons.append(
                f"rule_structured_fired: op='{op}', target_col='{features.target_column}', "
                f"template='top_n', top_n={features.top_n}, filters={len(features.filter_values)}, "
                f"source_id={features.target_source_id}"
            )
        else:
            reasons.append(
                f"rule_structured_fired: op='{op}', target_col='{features.target_column}', "
                f"group_by='{features.group_by_hint}', filters={len(features.filter_values)}, "
                f"source_id={features.target_source_id}"
            )
        return RouteDecision(
            route="structured",
            strategy="structured",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version="router-rules-v1",
        )
    else:
        if features.aggregation_intent is None:
            reasons.append("rule_structured_rejected: no_aggregation_intent")
        elif features.mappable_reason.startswith("unmapped_terms"):
            reasons.append(f"rule_structured_rejected: {features.mappable_reason}")
        elif features.row_identity_request:
            reasons.append(f"rule_structured_rejected: {features.mappable_reason}")
        elif not features.mappable:
            reasons.append(f"rule_structured_rejected: not_mappable ({features.mappable_reason})")
        elif features.target_source_id is None:
            reasons.append("rule_structured_rejected: no_single_structured_source_resolved")

    raw_cands = features.raw_identifier_candidates or features.identifier_candidates
    has_exact = (len(features.identifier_hits) > 0) or (len(raw_cands) > 0)
    if has_exact:
        detail = f"identifier_hits={features.identifier_hits}" if features.identifier_hits else f"identifier_candidates={raw_cands}"
        reasons.append(f"rule_exact_fired: {detail} -> strategy hybrid")
        return RouteDecision(
            route="exact",
            strategy="hybrid",
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version="router-rules-v1",
        )
    reasons.append("rule_exact_rejected: no_identifier_hits_or_candidates")

    if features.comparison_intent or features.multi_part:
        cross_encoder_ok = availability.get("cross_encoder_available", True) if availability is not None else True
        chosen_strat = "hybrid_rerank" if cross_encoder_ok else "hybrid"
        if not cross_encoder_ok:
            fallbacks.append("cross_encoder_unavailable: fallback from hybrid_rerank to hybrid")
        reasons.append(f"rule_complex_fired: comparison={features.comparison_intent}, multi_part={features.multi_part} -> strategy {chosen_strat}")
        return RouteDecision(
            route="complex",
            strategy=chosen_strat,
            reasons=reasons,
            signals=signals,
            fallbacks=fallbacks,
            rules_version="router-rules-v1",
        )
    reasons.append("rule_complex_rejected: neither comparison nor multi_part query")
    reasons.append("rule_semantic_fired: default RAG retrieval path -> strategy hybrid")
    return RouteDecision(
        route="semantic",
        strategy="hybrid",
        reasons=reasons,
        signals=signals,
        fallbacks=fallbacks,
        rules_version="router-rules-v1",
    )
