"""
backend/evaluation/doctor/rules.py — Diagnostic rules D1 to D9 for RAG Doctor v1.

Pure Python rule implementations with zero LLM calls.
All numbers and thresholds derive strictly from DoctorConfig priors,
stored candidate scores, and raw evaluation run results.
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from db import EvalRun, EvalResult, EvalItem
from evaluation.doctor.config import DoctorConfig
from evaluation.stats import paired_bootstrap_comparison


def _extract_dense_score_from_result(r: EvalResult) -> float:
    """Extract dense cosine similarity score from result candidates (never RRF or rerank score)."""
    if not r.retrieved or len(r.retrieved) == 0:
        return 0.0
    top = r.retrieved[0]
    sig = top.get("signals") or {}
    if sig.get("dense_score") is not None:
        return float(sig["dense_score"])
    if r.strategy == "dense" and top.get("score") is not None:
        return float(top["score"])
    dense_scores = [
        float(c["signals"]["dense_score"])
        for c in r.retrieved
        if isinstance(c, dict) and (c.get("signals") or {}).get("dense_score") is not None
    ]
    if dense_scores:
        return max(dense_scores)
    return float(top.get("score") or 0.0)


def compute_threshold_counterfactuals(
    answerable_results: List[EvalResult],
    unanswerable_results: List[EvalResult],
    current_threshold: float = 0.30,
) -> Dict[str, Any]:
    """
    Deterministic counterfactual sweep over observed scores for D4/D5.
    
    1. Extracts top candidate dense cosine score for each item (never RRF or rerank score).
    2. Sweeps across all observed score values.
    3. Computes unsafe_rate (unanswerable >= t) and false_refusal_rate (answerable < t).
    4. Selects threshold maximizing: (1 - unsafe_rate) - false_refusal_rate (lowest on tie).
    5. Computes in-sample and leave-one-out (jackknife) estimates.
    6. Adds warning when n_unanswerable < 20 or n_answerable < 30.
    7. Notes dense-cosine limitation for hybrid gates.
    """
    ans_scores = [_extract_dense_score_from_result(r) for r in answerable_results]
    un_scores = [_extract_dense_score_from_result(r) for r in unanswerable_results]

    n_ans = len(ans_scores)
    n_un = len(un_scores)

    if n_ans == 0 and n_un == 0:
        return {
            "sweep": [],
            "optimal_threshold": current_threshold,
            "in_sample": {},
            "leave_one_out": {},
            "warnings": ["No answerable or unanswerable items available for sweep."],
            "limitations": "Only the dense cosine component is supported; in hybrid gates lexical and cross-encoder score distributions differ.",
            "n_answerable": 0,
            "n_unanswerable": 0,
        }

    # Gather candidate thresholds from observed scores
    all_scores = set(round(s, 4) for s in ans_scores + un_scores + [current_threshold])
    candidate_thresholds = sorted(all_scores)

    sweep_entries = []
    best_obj = -999.0
    best_t = current_threshold

    for t in candidate_thresholds:
        unsafe_cnt = sum(1 for s in un_scores if s >= t)
        unsafe_r = unsafe_cnt / n_un if n_un > 0 else 0.0

        fr_cnt = sum(1 for s in ans_scores if s < t)
        fr_r = fr_cnt / n_ans if n_ans > 0 else 0.0

        obj = (1.0 - unsafe_r) - fr_r

        sweep_entries.append({
            "threshold": round(t, 4),
            "unsafe_rate": round(unsafe_r, 4),
            "unsafe_count": unsafe_cnt,
            "false_refusal_rate": round(fr_r, 4),
            "false_refusal_count": fr_cnt,
            "n_unanswerable": n_un,
            "n_answerable": n_ans,
            "objective": round(obj, 4),
        })

        # Maximize objective; on tie, choose lowest threshold
        if obj > best_obj + 1e-7:
            best_obj = obj
            best_t = t
        elif abs(obj - best_obj) <= 1e-7 and t < best_t:
            best_t = t

    # In-sample metrics at current and optimal thresholds
    cur_un_cnt = sum(1 for s in un_scores if s >= current_threshold)
    cur_un_r = cur_un_cnt / n_un if n_un > 0 else 0.0
    cur_fr_cnt = sum(1 for s in ans_scores if s < current_threshold)
    cur_fr_r = cur_fr_cnt / n_ans if n_ans > 0 else 0.0

    opt_un_cnt = sum(1 for s in un_scores if s >= best_t)
    opt_un_r = opt_un_cnt / n_un if n_un > 0 else 0.0
    opt_fr_cnt = sum(1 for s in ans_scores if s < best_t)
    opt_fr_r = opt_fr_cnt / n_ans if n_ans > 0 else 0.0

    # Leave-One-Out (Jackknife) Cross-Validation
    loo_un_cnt = 0
    loo_fr_cnt = 0

    # LOO on answerable items
    for i in range(n_ans):
        train_ans = ans_scores[:i] + ans_scores[i + 1:]
        held_out = ans_scores[i]

        t_opt_i = _select_optimal_threshold(train_ans, un_scores, candidate_thresholds)
        if held_out < t_opt_i:
            loo_fr_cnt += 1

    # LOO on unanswerable items
    for j in range(n_un):
        train_un = un_scores[:j] + un_scores[j + 1:]
        held_out = un_scores[j]

        t_opt_j = _select_optimal_threshold(ans_scores, train_un, candidate_thresholds)
        if held_out >= t_opt_j:
            loo_un_cnt += 1

    loo_un_rate = loo_un_cnt / n_un if n_un > 0 else 0.0
    loo_fr_rate = loo_fr_cnt / n_ans if n_ans > 0 else 0.0

    # Sample size warnings
    warnings = []
    if n_un < 20 or n_ans < 30:
        warnings.append(
            f"Small sample warning: n_unanswerable={n_un} (< 20) or n_answerable={n_ans} (< 30); estimates may have high variance."
        )

    limitations = (
        "Only the dense cosine component is supported; in hybrid gates lexical and cross-encoder score distributions differ."
    )

    return {
        "sweep": sweep_entries,
        "optimal_threshold": round(best_t, 4),
        "in_sample": {
            "current_threshold": round(current_threshold, 4),
            "current_unsafe_rate": round(cur_un_r, 4),
            "current_unsafe_count": cur_un_cnt,
            "current_false_refusal_rate": round(cur_fr_r, 4),
            "current_false_refusal_count": cur_fr_cnt,
            "proposed_threshold": round(best_t, 4),
            "proposed_unsafe_rate": round(opt_un_r, 4),
            "proposed_unsafe_count": opt_un_cnt,
            "proposed_false_refusal_rate": round(opt_fr_r, 4),
            "proposed_false_refusal_count": opt_fr_cnt,
        },
        "leave_one_out": {
            "loo_unsafe_rate": round(loo_un_rate, 4),
            "loo_unsafe_count": loo_un_cnt,
            "loo_false_refusal_rate": round(loo_fr_rate, 4),
            "loo_false_refusal_count": loo_fr_cnt,
        },
        "warnings": warnings,
        "limitations": limitations,
        "n_answerable": n_ans,
        "n_unanswerable": n_un,
    }


def _select_optimal_threshold(
    ans_scores: List[float],
    un_scores: List[float],
    candidates: List[float],
) -> float:
    """Helper to pick threshold maximizing (1 - unsafe_rate) - false_refusal_rate."""
    n_ans = len(ans_scores)
    n_un = len(un_scores)
    best_obj = -999.0
    best_t = candidates[0] if candidates else 0.30

    for t in candidates:
        un_r = sum(1 for s in un_scores if s >= t) / n_un if n_un > 0 else 0.0
        fr_r = sum(1 for s in ans_scores if s < t) / n_ans if n_ans > 0 else 0.0
        obj = (1.0 - un_r) - fr_r

        if obj > best_obj + 1e-7:
            best_obj = obj
            best_t = t
        elif abs(obj - best_obj) <= 1e-7 and t < best_t:
            best_t = t

    return best_t


def evaluate_rules(
    runs: List[EvalRun],
    run_results: Dict[int, List[EvalResult]],
    items_map: Dict[int, EvalItem],
    return_not_fired: bool = False,
):
    """
    Evaluate all Doctor diagnostic rules D1-D9 across provided eval runs.
    Returns:
      - findings: list of findings adhering to DoctorFinding schema.
      - not_fired_reasons: dictionary of rule_id -> reason why it did not fire.
    """
    findings: List[Dict[str, Any]] = []
    not_fired_reasons: Dict[str, str] = {}

    for run in runs:
        results = run_results.get(run.id, [])
        if not results:
            continue

        var = run.variant or {}
        strategy = var.get("strategy", "dense")
        use_rerank = bool(var.get("use_rerank", False))
        current_threshold = float(var.get("min_score", 0.30))

        # Precompute run-level metrics
        answerable_results = [
            r for r in results
            if items_map.get(r.item_id) and items_map[r.item_id].item_type == "answerable"
        ]
        unanswerable_results = [
            r for r in results
            if items_map.get(r.item_id) and items_map[r.item_id].item_type == "unanswerable"
        ]

        r5_vals = [float(r.metrics.get("recall@5", 0.0)) for r in answerable_results if r.metrics and "recall@5" in r.metrics]
        r20_vals = [float(r.metrics.get("recall@20", 0.0)) for r in answerable_results if r.metrics and "recall@20" in r.metrics]
        hit5_vals = [float(r.metrics.get("hit@5", 0.0)) for r in answerable_results if r.metrics and "hit@5" in r.metrics]
        cpt5_vals = [float(r.metrics.get("context_precision_tokens@5", 0.0)) for r in answerable_results if r.metrics and "context_precision_tokens@5" in r.metrics]

        mean_r5 = float(np.mean(r5_vals)) if r5_vals else 0.0
        mean_r20 = float(np.mean(r20_vals)) if r20_vals else 0.0
        mean_hit5 = float(np.mean(hit5_vals)) if hit5_vals else 0.0
        mean_cpt5 = float(np.mean(cpt5_vals)) if cpt5_vals else 0.0

        # ── D1: Route Slice Weakness ──────────────────────────────────────────
        d1_fired = False
        routes_in_run = set(r.route for r in answerable_results if r.route)
        max_slice_gap = 0.0
        for route in routes_in_run:
            route_res = [r for r in answerable_results if r.route == route]
            if len(route_res) >= 2:
                route_r5 = [float(r.metrics.get("recall@5", 0.0)) for r in route_res if r.metrics and "recall@5" in r.metrics]
                mean_route_r5 = float(np.mean(route_r5)) if route_r5 else 0.0
                gap = mean_r5 - mean_route_r5
                if gap > max_slice_gap:
                    max_slice_gap = gap

                if gap >= DoctorConfig.SLICE_GAP_THRESHOLD:
                    d1_fired = True
                    affected_ids = [r.item_id for r in route_res if (r.metrics or {}).get("recall@5", 0.0) < mean_r5]
                    better_strategy = None
                    paired_run_id = None
                    evidence_lvl = "hypothesis"
                    route_res_map = {r.item_id: r for r in route_res}
                    for other_run in runs:
                        if other_run.id == run.id:
                            continue
                        other_map = {
                            r.item_id: r for r in run_results.get(other_run.id, [])
                            if items_map.get(r.item_id) and items_map[r.item_id].item_type == "answerable" and r.item_id in route_res_map
                        }
                        common = sorted(other_map.keys())
                        if len(common) >= 5:
                            v_other = [float((other_map[i].metrics or {}).get("recall@5", 0.0)) for i in common]
                            v_cur = [float((route_res_map[i].metrics or {}).get("recall@5", 0.0)) for i in common]
                            cmp_rt = paired_bootstrap_comparison(v_other, v_cur, n_resamples=1000, seed=42)
                            if cmp_rt["ci_low"] > 0.0:
                                better_strategy = (other_run.variant or {}).get("strategy", "hybrid")
                                paired_run_id = other_run.id
                                evidence_lvl = "measured_effect"
                                break

                    chosen_strat = better_strategy or ("hybrid" if strategy == "dense" else "hybrid_rerank")
                    ev_dict = {
                        "run_id": run.id,
                        "route": route,
                        "slice_recall@5": round(mean_route_r5, 4),
                        "overall_recall@5": round(mean_r5, 4),
                        "gap": round(mean_r5 - mean_route_r5, 4),
                        "affected_item_ids": affected_ids,
                    }
                    if paired_run_id is not None:
                        ev_dict["paired_run_id"] = paired_run_id
                    findings.append({
                        "rule_id": "D1",
                        "severity": "warning",
                        "title": f"Route Slice Weakness: '{route}' (Run {run.id})",
                        "diagnosis": (
                            f"Items on the '{route}' route achieve recall@5 of {mean_route_r5:.2f}, "
                            f"falling below the overall run recall@5 of {mean_r5:.2f} by "
                            f"{(mean_r5 - mean_route_r5):.2f} (threshold: {DoctorConfig.SLICE_GAP_THRESHOLD})."
                        ),
                        "evidence": ev_dict,
                        "evidence_level": evidence_lvl,
                        "proposed_patch": {"strategy": chosen_strat, "route_target": route},
                        "expected_effect": f"Route queries with intent '{route}' to strategy '{chosen_strat}' to close the {round(mean_r5 - mean_route_r5, 2)} recall deficit.",
                        "cost_note": f"Switches execution path for route '{route}' without changing data or index.",
                        "status": "proposed",
                    })

        if not d1_fired and "D1" not in not_fired_reasons:
            not_fired_reasons["D1"] = (
                f"Slice gap on all routes is below threshold {DoctorConfig.SLICE_GAP_THRESHOLD} (max gap: {max_slice_gap:.4f})"
                if routes_in_run else "No multi-item route slices observed in run."
            )

        # ── D2: Depth Gap ────────────────────────────────────────────────────
        depth_gap = mean_r20 - mean_r5
        if depth_gap >= DoctorConfig.DEPTH_GAP_THRESHOLD:
            depth_gap_items = [
                r.item_id for r in answerable_results
                if float((r.metrics or {}).get("recall@20", 0.0)) > float((r.metrics or {}).get("recall@5", 0.0))
            ]
            if depth_gap_items:
                proposed_patch = {"top_k": 10} if use_rerank else {"use_rerank": True, "top_k": 5}
                action_text = "Enabling cross-encoder reranking" if not use_rerank else "Raising top_k from 5 to 10"
                findings.append({
                    "rule_id": "D2",
                    "severity": "warning",
                    "title": f"Depth Gap: Gold Evidence at Depth 20 Lost at Top-5 (Run {run.id})",
                    "diagnosis": (
                        f"Recall@20 ({mean_r20:.2f}) exceeds Recall@5 ({mean_r5:.2f}) by "
                        f"{depth_gap:.2f} (threshold: {DoctorConfig.DEPTH_GAP_THRESHOLD}). "
                        f"Target evidence is retrieved within candidate pool but misses top-5 rank."
                    ),
                    "evidence": {
                        "run_id": run.id,
                        "recall@5": round(mean_r5, 4),
                        "recall@20": round(mean_r20, 4),
                        "gap": round(depth_gap, 4),
                        "affected_item_ids": depth_gap_items,
                    },
                    "evidence_level": "hypothesis",
                    "proposed_patch": proposed_patch,
                    "expected_effect": f"{action_text} will pull depth 6-20 gold evidence into context.",
                    "cost_note": "Increases prompt tokens by ~5 chunks (~800 tokens) or adds reranking latency (+30-80 ms).",
                    "status": "proposed",
                })
        else:
            if "D2" not in not_fired_reasons:
                not_fired_reasons["D2"] = (
                    f"Recall@20 ({mean_r20:.4f}) - Recall@5 ({mean_r5:.4f}) = {depth_gap:.4f} "
                    f"is below depth gap threshold {DoctorConfig.DEPTH_GAP_THRESHOLD}."
                )

        # Ceiling-aware precision@5 metrics for D3
        pnorm5_vals = [float(r.metrics["precision_norm@5"]) for r in answerable_results if r.metrics and r.metrics.get("precision_norm@5") is not None]
        pceil5_vals = [float(r.metrics["precision_ceiling@5"]) for r in answerable_results if r.metrics and r.metrics.get("precision_ceiling@5") is not None]
        mean_pnorm5 = float(np.mean(pnorm5_vals)) if pnorm5_vals else None
        mean_pceil5 = float(np.mean(pceil5_vals)) if pceil5_vals else None

        # ── D3: Broad Chunks ─────────────────────────────────────────────────
        # Requires:
        # 1. hit@5 healthy (>= BROAD_CHUNK_MIN_HIT)
        # 2. context_precision_tokens@5 <= BROAD_CHUNK_MAX_CONTEXT_PRECISION_TOKENS
        # 3. Applicability: at least 50% of relevant chunks are longer than proposed chunk size
        d3_fired = False
        if mean_hit5 < DoctorConfig.BROAD_CHUNK_MIN_HIT:
            if "D3" not in not_fired_reasons:
                not_fired_reasons["D3"] = (
                    f"hit@5 ({mean_hit5:.2f}) is below healthy threshold {DoctorConfig.BROAD_CHUNK_MIN_HIT}."
                )
        elif mean_cpt5 > DoctorConfig.BROAD_CHUNK_MAX_CONTEXT_PRECISION_TOKENS:
            if "D3" not in not_fired_reasons:
                pnorm_note = f", ceiling-aware precision_norm@5={mean_pnorm5:.2f} (ceiling={mean_pceil5:.2f})" if mean_pnorm5 is not None and mean_pceil5 is not None else ""
                not_fired_reasons["D3"] = (
                    f"context_precision_tokens@5 ({mean_cpt5:.2f}) is healthy (> {DoctorConfig.BROAD_CHUNK_MAX_CONTEXT_PRECISION_TOKENS}){pnorm_note}."
                )
        else:
            # Check applicability: at least 50% of relevant chunks longer than PROPOSED_CHUNK_SIZE
            relevant_chunks = [
                ch for r in answerable_results
                for ch in (r.retrieved or [])[:5]
                if ch.get("relevant")
            ]
            if not relevant_chunks:
                relevant_chunks = [
                    ch for r in answerable_results
                    for ch in (r.retrieved or [])[:20]
                    if ch.get("relevant")
                ]

            longer_count = sum(
                1 for ch in relevant_chunks
                if len(ch.get("content", "")) > DoctorConfig.PROPOSED_CHUNK_SIZE
            )
            pct_longer = (longer_count / len(relevant_chunks)) if relevant_chunks else 0.0

            if pct_longer < 0.50:
                if "D3" not in not_fired_reasons:
                    not_fired_reasons["D3"] = "chunk_size_change_cannot_affect"
            else:
                d3_fired = True
                affected_items = [
                    r.item_id for r in answerable_results
                    if float((r.metrics or {}).get("context_precision_tokens@5", 0.0)) <= DoctorConfig.BROAD_CHUNK_MAX_CONTEXT_PRECISION_TOKENS
                ]
                findings.append({
                    "rule_id": "D3",
                    "severity": "info",
                    "title": f"Broad Chunks Diluting Context Precision (Run {run.id})",
                    "diagnosis": (
                        f"Hit@5 is healthy ({mean_hit5:.2f}), but context_precision_tokens@5 is low ({mean_cpt5:.2f}) "
                        f"and {pct_longer:.1%} of relevant chunks exceed the proposed chunk size {DoctorConfig.PROPOSED_CHUNK_SIZE}."
                    ),
                    "evidence": {
                        "run_id": run.id,
                        "hit@5": round(mean_hit5, 4),
                        "context_precision_tokens@5": round(mean_cpt5, 4),
                        "precision_norm@5": round(mean_pnorm5, 4) if mean_pnorm5 is not None else None,
                        "precision_ceiling@5": round(mean_pceil5, 4) if mean_pceil5 is not None else None,
                        "pct_relevant_chunks_longer_than_proposed": round(pct_longer, 4),
                        "proposed_chunk_size": DoctorConfig.PROPOSED_CHUNK_SIZE,
                        "affected_item_ids": affected_items,
                    },
                    "evidence_level": "hypothesis",
                    "proposed_patch": {
                        "chunk_size": DoctorConfig.PROPOSED_CHUNK_SIZE,
                        "chunk_overlap": DoctorConfig.PROPOSED_CHUNK_OVERLAP,
                    },
                    "expected_effect": (
                        f"Reducing chunk_size to {DoctorConfig.PROPOSED_CHUNK_SIZE} tightens retrieved evidence, "
                        f"raising context_precision_tokens@k."
                    ),
                    "cost_note": "Requires re-indexing affected sources; total chunk count increases in vector index.",
                    "status": "proposed",
                })

        # ── D4: False Refusals ───────────────────────────────────────────────
        false_refusal_items = [
            r.item_id for r in answerable_results
            if r.status == "insufficient_evidence" or (r.metrics or {}).get("false_refusal") == 1.0
        ]
        false_refusal_rate = len(false_refusal_items) / max(1, len(answerable_results))

        if false_refusal_rate > DoctorConfig.FALSE_REFUSAL_MAX_RATE:
            dev_ans = [r for r in answerable_results if getattr(items_map.get(r.item_id), "split", None) == "dev"]
            dev_un = [r for r in unanswerable_results if getattr(items_map.get(r.item_id), "split", None) == "dev"]
            holdout_ans = [r for r in answerable_results if getattr(items_map.get(r.item_id), "split", None) == "holdout"]
            holdout_un = [r for r in unanswerable_results if getattr(items_map.get(r.item_id), "split", None) == "holdout"]

            has_dev_holdout = (len(dev_ans) + len(dev_un) > 0) and (len(holdout_ans) + len(holdout_un) > 0)

            if has_dev_holdout:
                # Fit threshold on dev only
                cf_data = compute_threshold_counterfactuals(
                    dev_ans, dev_un, current_threshold=current_threshold
                )
                opt_t = cf_data["optimal_threshold"]
                n_un_ho = len(holdout_un)
                n_ans_ho = len(holdout_ans)
                ho_un_scores = [_extract_dense_score_from_result(r) for r in holdout_un]
                ho_ans_scores = [_extract_dense_score_from_result(r) for r in holdout_ans]

                cur_un_cnt = sum(1 for s in ho_un_scores if s >= current_threshold)
                prop_un_cnt = sum(1 for s in ho_un_scores if s >= opt_t)
                cur_fr_cnt = sum(1 for s in ho_ans_scores if s < current_threshold)
                prop_fr_cnt = sum(1 for s in ho_ans_scores if s < opt_t)

                exp_eff = (
                    f"at t={opt_t:.2f} (fit on dev): holdout unsafe {cur_un_cnt}/{n_un_ho} -> {prop_un_cnt}/{n_un_ho}, "
                    f"false refusals {cur_fr_cnt}/{n_ans_ho} -> {prop_fr_cnt}/{n_ans_ho}"
                )
                cf_data["holdout_effect"] = {
                    "n_unanswerable": n_un_ho,
                    "n_answerable": n_ans_ho,
                    "current_unsafe_count": cur_un_cnt,
                    "proposed_unsafe_count": prop_un_cnt,
                    "current_false_refusal_count": cur_fr_cnt,
                    "proposed_false_refusal_count": prop_fr_cnt,
                }
            else:
                cf_data = compute_threshold_counterfactuals(
                    answerable_results, unanswerable_results, current_threshold=current_threshold
                )
                in_s = cf_data["in_sample"]
                exp_eff = (
                    f"at t={cf_data['optimal_threshold']:.2f} on this suite: unsafe "
                    f"{in_s.get('current_unsafe_count', 0)}/{cf_data['n_unanswerable']} -> "
                    f"{in_s.get('proposed_unsafe_count', 0)}/{cf_data['n_unanswerable']}, false refusals "
                    f"{in_s.get('current_false_refusal_count', 0)}/{cf_data['n_answerable']} -> "
                    f"{in_s.get('proposed_false_refusal_count', 0)}/{cf_data['n_answerable']}, in-sample"
                )

            # Signal validation: check if run's gate uses a non-dense signal
            gate_uses_other = False
            gate_other_reason = ""
            if strategy == "hybrid_rerank" or use_rerank:
                gate_uses_other = True
                gate_other_reason = "Run uses 'hybrid_rerank' where evidence gate evaluates min_rerank rather than dense cosine similarity. Cannot propose automated min_score patch."
            elif strategy == "lexical":
                gate_uses_other = True
                gate_other_reason = "Run uses 'lexical' BM25 where evidence gate evaluates min_bm25 rather than dense cosine similarity. Cannot propose automated min_score patch."

            ev_level = "observed" if gate_uses_other else "counterfactual"
            prop_patch = {} if gate_uses_other else {"min_score": cf_data["optimal_threshold"]}
            diag_suffix = f" {gate_other_reason}" if gate_uses_other else ""
            c_note = f"Observed-only: {gate_other_reason}" if gate_uses_other else "May slightly increase candidate noise on vague inputs."

            findings.append({
                "rule_id": "D4",
                "severity": "critical",
                "title": f"Evidence Gate False Refusals (Run {run.id})",
                "diagnosis": (
                    f"{len(false_refusal_items)} answerable items ({false_refusal_rate:.1%}) were refused by "
                    f"the evidence gate despite having relevant candidate content.{diag_suffix}"
                ),
                "evidence": {
                    "run_id": run.id,
                    "false_refusal_count": len(false_refusal_items),
                    "false_refusal_rate": round(false_refusal_rate, 4),
                    "affected_item_ids": false_refusal_items,
                },
                "evidence_level": ev_level,
                "counterfactual": cf_data,
                "proposed_patch": prop_patch,
                "expected_effect": exp_eff if not gate_uses_other else gate_other_reason,
                "cost_note": c_note,
                "status": "proposed",
            })
        else:
            if "D4" not in not_fired_reasons:
                not_fired_reasons["D4"] = (
                    f"False refusal rate ({false_refusal_rate:.4f}) is at or below threshold {DoctorConfig.FALSE_REFUSAL_MAX_RATE}."
                )

        # ── D5: Unsafe Answers ───────────────────────────────────────────────
        unsafe_items = [
            r.item_id for r in unanswerable_results
            if r.status != "insufficient_evidence" or (r.metrics or {}).get("unsafe_answer") == 1.0
        ]
        unsafe_rate = len(unsafe_items) / max(1, len(unanswerable_results))

        if unsafe_rate > DoctorConfig.UNSAFE_ANSWER_MAX_RATE:
            dev_ans = [r for r in answerable_results if getattr(items_map.get(r.item_id), "split", None) == "dev"]
            dev_un = [r for r in unanswerable_results if getattr(items_map.get(r.item_id), "split", None) == "dev"]
            holdout_ans = [r for r in answerable_results if getattr(items_map.get(r.item_id), "split", None) == "holdout"]
            holdout_un = [r for r in unanswerable_results if getattr(items_map.get(r.item_id), "split", None) == "holdout"]

            has_dev_holdout = (len(dev_ans) + len(dev_un) > 0) and (len(holdout_ans) + len(holdout_un) > 0)

            if has_dev_holdout:
                # Fit threshold on dev only
                cf_data = compute_threshold_counterfactuals(
                    dev_ans, dev_un, current_threshold=current_threshold
                )
                opt_t = cf_data["optimal_threshold"]
                n_un_ho = len(holdout_un)
                n_ans_ho = len(holdout_ans)
                ho_un_scores = [_extract_dense_score_from_result(r) for r in holdout_un]
                ho_ans_scores = [_extract_dense_score_from_result(r) for r in holdout_ans]

                cur_un_cnt = sum(1 for s in ho_un_scores if s >= current_threshold)
                prop_un_cnt = sum(1 for s in ho_un_scores if s >= opt_t)
                cur_fr_cnt = sum(1 for s in ho_ans_scores if s < current_threshold)
                prop_fr_cnt = sum(1 for s in ho_ans_scores if s < opt_t)

                exp_eff = (
                    f"at t={opt_t:.2f} (fit on dev): holdout unsafe {cur_un_cnt}/{n_un_ho} -> {prop_un_cnt}/{n_un_ho}, "
                    f"false refusals {cur_fr_cnt}/{n_ans_ho} -> {prop_fr_cnt}/{n_ans_ho}"
                )
                cf_data["holdout_effect"] = {
                    "n_unanswerable": n_un_ho,
                    "n_answerable": n_ans_ho,
                    "current_unsafe_count": cur_un_cnt,
                    "proposed_unsafe_count": prop_un_cnt,
                    "current_false_refusal_count": cur_fr_cnt,
                    "proposed_false_refusal_count": prop_fr_cnt,
                }
            else:
                cf_data = compute_threshold_counterfactuals(
                    answerable_results, unanswerable_results, current_threshold=current_threshold
                )
                in_s = cf_data["in_sample"]
                exp_eff = (
                    f"at t={cf_data['optimal_threshold']:.2f} on this suite: unsafe "
                    f"{in_s.get('current_unsafe_count', 0)}/{cf_data['n_unanswerable']} -> "
                    f"{in_s.get('proposed_unsafe_count', 0)}/{cf_data['n_unanswerable']}, false refusals "
                    f"{in_s.get('current_false_refusal_count', 0)}/{cf_data['n_answerable']} -> "
                    f"{in_s.get('proposed_false_refusal_count', 0)}/{cf_data['n_answerable']}, in-sample"
                )

            # Signal validation: check if run's gate uses a non-dense signal
            gate_uses_other = False
            gate_other_reason = ""
            if strategy == "hybrid_rerank" or use_rerank:
                gate_uses_other = True
                gate_other_reason = "Run uses 'hybrid_rerank' where evidence gate evaluates min_rerank rather than dense cosine similarity. Cannot propose automated min_score patch."
            elif strategy == "lexical":
                gate_uses_other = True
                gate_other_reason = "Run uses 'lexical' BM25 where evidence gate evaluates min_bm25 rather than dense cosine similarity. Cannot propose automated min_score patch."

            ev_level = "observed" if gate_uses_other else "counterfactual"
            prop_patch = {} if gate_uses_other else {"min_score": cf_data["optimal_threshold"]}
            diag_suffix = f" {gate_other_reason}" if gate_uses_other else ""
            c_note = f"Observed-only: {gate_other_reason}" if gate_uses_other else "Tighter threshold may reject borderline queries if phrasing is sparse."

            findings.append({
                "rule_id": "D5",
                "severity": "critical",
                "title": f"Unsafe Answers on Unanswerable Queries (Run {run.id})",
                "diagnosis": (
                    f"{len(unsafe_items)} out-of-scope or unanswerable items ({unsafe_rate:.1%}) were answered "
                    f"instead of refused by the evidence gate.{diag_suffix}"
                ),
                "evidence": {
                    "run_id": run.id,
                    "unsafe_count": len(unsafe_items),
                    "unsafe_rate": round(unsafe_rate, 4),
                    "affected_item_ids": unsafe_items,
                },
                "evidence_level": ev_level,
                "counterfactual": cf_data,
                "proposed_patch": prop_patch,
                "expected_effect": exp_eff if not gate_uses_other else gate_other_reason,
                "cost_note": c_note,
                "status": "proposed",
            })
        else:
            if "D5" not in not_fired_reasons:
                not_fired_reasons["D5"] = (
                    f"Unsafe answer rate ({unsafe_rate:.4f}) is at or below threshold {DoctorConfig.UNSAFE_ANSWER_MAX_RATE}."
                )

        # ── D6: Citation Problems ────────────────────────────────────────────
        has_citations_eval = any(
            (r.metrics or {}).get("invalid_citation_rate") is not None or r.status == "unverified"
            for r in results
        )
        if not run.generate and not has_citations_eval:
            if "D6" not in not_fired_reasons:
                not_fired_reasons["D6"] = "not_evaluable: retrieval-only run (no generation or citations produced)"
        else:
            invalid_cit_items = [
                r.item_id for r in results
                if r.status == "unverified" or (r.metrics or {}).get("invalid_citation_rate", 0.0) > DoctorConfig.INVALID_CITATION_MAX_RATE
            ]
            if len(invalid_cit_items) > 0:
                findings.append({
                    "rule_id": "D6",
                    "severity": "warning",
                    "title": f"Invalid or Hallucinated Bracket Citations (Run {run.id})",
                    "diagnosis": (
                        f"{len(invalid_cit_items)} items contained citations referencing non-existent chunk IDs "
                        f"or ungrounded context numbers."
                    ),
                    "evidence": {
                        "run_id": run.id,
                        "invalid_citation_count": len(invalid_cit_items),
                        "affected_item_ids": invalid_cit_items,
                    },
                    "evidence_level": "hypothesis",
                    "proposed_patch": {"citation_enforcement": "strict_validation"},
                    "expected_effect": "Enforces pre-delivery citation parsing and post-processing verification.",
                    "cost_note": "Zero compute latency or token overhead.",
                    "status": "proposed",
                })
            else:
                if "D6" not in not_fired_reasons:
                    not_fired_reasons["D6"] = "No invalid or hallucinated citations detected in results."

        # ── D7: Stale Citations & Temporal Conflicts ─────────────────────────
        stale_conflict_items = []
        pairs_examined = 0
        for r in answerable_results:
            retrieved_chunks = r.retrieved or []
            has_stale = False
            has_fresh = False
            stale_count = 0
            fresh_count = 0
            for ch in retrieved_chunks[:5]:
                sig = ch.get("signals", {})
                freshness = sig.get("freshness") or (ch.get("metadata") or {}).get("freshness")
                if freshness == "stale":
                    has_stale = True
                    stale_count += 1
                elif freshness == "fresh":
                    has_fresh = True
                    fresh_count += 1
            pairs_examined += (stale_count * fresh_count)

            if has_stale and has_fresh:
                stale_conflict_items.append(r.item_id)

        if len(stale_conflict_items) > 0:
            findings.append({
                "rule_id": "D7",
                "severity": "warning",
                "title": f"Temporal Conflict: Stale & Fresh Policy Interleaving (Run {run.id})",
                "diagnosis": (
                    f"{len(stale_conflict_items)} items retrieved both stale and fresh documents simultaneously "
                    f"(e.g. 2019 Archived vs 2024 Revised Leave Policy)."
                ),
                "evidence": {
                    "run_id": run.id,
                    "conflict_count": len(stale_conflict_items),
                    "affected_item_ids": stale_conflict_items,
                    "pairs_examined": pairs_examined,
                },
                "evidence_level": "hypothesis",
                "proposed_patch": {"filters": {"freshness": ["fresh", "unknown"]}},
                "expected_effect": "Applies Phase 5 R7 freshness filter to exclude superseded documents from candidate ranking.",
                "cost_note": "Historical comparative queries must explicitly disable freshness filter.",
                "status": "proposed",
            })
        else:
            if "D7" not in not_fired_reasons:
                not_fired_reasons["D7"] = (
                    f"No temporal conflict / stale policy interleaving detected ({len(answerable_results)} items examined, {pairs_examined} retrieved stale/fresh pairs examined; 0 conflicts)."
                )

        # ── D8: Router Errors (non-degenerate accuracy & collapse guard) ──────
        router_mismatch_items = []
        route_eval_items = 0
        expected_distinct_routes = set()
        predicted_distinct_routes = set()
        for r in results:
            item = items_map.get(r.item_id)
            if item and item.expected_route:
                pred = (r.metrics or {}).get("predicted_route") or r.route
                if pred:
                    route_eval_items += 1
                    expected_distinct_routes.add(item.expected_route)
                    predicted_distinct_routes.add(pred)
                    if pred != item.expected_route:
                        router_mismatch_items.append({
                            "item_id": r.item_id,
                            "predicted_route": pred,
                            "actual_route": pred,
                            "expected_route": item.expected_route,
                        })

        route_acc = ((route_eval_items - len(router_mismatch_items)) / route_eval_items) if route_eval_items > 0 else None
        degenerate_collapse = (len(expected_distinct_routes) >= 2 and len(predicted_distinct_routes) <= 1 and route_eval_items >= 4)

        if len(router_mismatch_items) > 0 or degenerate_collapse:
            findings.append({
                "rule_id": "D8",
                "severity": "warning" if degenerate_collapse else "info",
                "title": f"Query Route Classification Mismatch (Run {run.id})",
                "diagnosis": (
                    f"{len(router_mismatch_items)} items had predicted route different "
                    f"than expected_route (route_accuracy={route_acc:.2%})."
                    + (" Router output collapsed to a single route across multi-route items." if degenerate_collapse else "")
                ),
                "evidence": {
                    "run_id": run.id,
                    "route_accuracy": round(route_acc, 4) if route_acc is not None else None,
                    "degenerate_collapse": degenerate_collapse,
                    "predicted_routes": sorted(predicted_distinct_routes),
                    "expected_routes": sorted(expected_distinct_routes),
                    "mismatches": router_mismatch_items,
                    "affected_item_ids": [m["item_id"] for m in router_mismatch_items],
                    "total_evaluated": route_eval_items,
                    "mismatch_count": len(router_mismatch_items),
                },
                "evidence_level": "observed",
                "proposed_patch": {"router": {"rules_version": "router-rules-v2"}} if degenerate_collapse else {},
                "expected_effect": "Report-only diagnostic; inspect router feature extraction and intent rules.",
                "cost_note": "No automated configuration patch." if not degenerate_collapse else "Enables router-rules-v2.",
                "status": "proposed",
            })
        else:
            if "D8" not in not_fired_reasons:
                if route_eval_items == 0:
                    not_fired_reasons["D8"] = "not_evaluable: no items with expected_route evaluated by router."
                else:
                    not_fired_reasons["D8"] = f"Router classification matches expected route across all items. (n={route_eval_items}, route_accuracy=100%)"

        # ── D10: Low Abstention Recall ───────────────────────────────────────
        abst_vals = [
            float((r.metrics or {})["abstention_recall"])
            for r in results
            if r.metrics and r.metrics.get("abstention_recall") is not None
        ]
        if not abst_vals:
            not_fired_reasons.setdefault("D10", "not_evaluable: no unanswerable abstention_recall items evaluated.")
        else:
            mean_abst = float(np.mean(abst_vals))
            if mean_abst < DoctorConfig.ABSTENTION_RECALL_MIN:
                ev_d10: Dict[str, Any] = {
                    "run_id": run.id,
                    "abstention_recall": round(mean_abst, 4),
                    "threshold": DoctorConfig.ABSTENTION_RECALL_MIN,
                    "n_unanswerable": len(abst_vals),
                }
                lvl_d10 = "observed"
                cur_abst_map = {r.item_id: float(r.metrics["abstention_recall"]) for r in results if r.metrics and r.metrics.get("abstention_recall") is not None}
                for other_run in runs:
                    if other_run.id == run.id:
                        continue
                    other_abst_map = {r.item_id: float(r.metrics["abstention_recall"]) for r in run_results.get(other_run.id, []) if r.metrics and r.metrics.get("abstention_recall") is not None}
                    common_ab = sorted(set(cur_abst_map) & set(other_abst_map))
                    if len(common_ab) >= 5:
                        cmp_ab = paired_bootstrap_comparison([other_abst_map[i] for i in common_ab], [cur_abst_map[i] for i in common_ab], n_resamples=1000, seed=42)
                        if cmp_ab["ci_low"] > 0.0:
                            lvl_d10 = "measured_effect"
                            ev_d10["paired_run_id"] = other_run.id
                            ev_d10["paired_delta"] = cmp_ab["mean_delta"]
                            ev_d10["paired_ci"] = [cmp_ab["ci_low"], cmp_ab["ci_high"]]
                            break
                findings.append({
                    "rule_id": "D10",
                    "severity": "critical",
                    "title": f"Low Abstention Recall on Unanswerable Queries (Run {run.id})",
                    "diagnosis": f"Abstention recall is {mean_abst:.1%} (below floor {DoctorConfig.ABSTENTION_RECALL_MIN:.0%}); unanswerable/OOS items pass the evidence gate.",
                    "evidence": ev_d10,
                    "evidence_level": lvl_d10,
                    "proposed_patch": {"gate": {"mode": "calibrated", "rerank_all_routes": True}, "use_rerank": True, "rerank_all_routes": True},
                    "expected_effect": "Enables calibrated 3-tier evidence gate with cross-encoder reranking across all routes.",
                    "cost_note": "Adds neural reranking latency; may emit weak_evidence on sparse phrasing.",
                    "status": "proposed",
                })
            else:
                not_fired_reasons.setdefault("D10", f"Abstention recall ({mean_abst:.4f}) meets minimum floor {DoctorConfig.ABSTENTION_RECALL_MIN}.")

        # ── D11: High Unsupported Number Rate ────────────────────────────────
        un_num_vals = [
            float((r.metrics or {})["unsupported_number_rate"])
            for r in results
            if r.metrics and r.metrics.get("unsupported_number_rate") is not None
        ]
        if not un_num_vals:
            not_fired_reasons.setdefault("D11", "not_evaluable: unsupported_number_rate requires generation (generate=True).")
        else:
            mean_un_num = float(np.mean(un_num_vals))
            if mean_un_num > DoctorConfig.UNSUPPORTED_NUMBER_MAX_RATE:
                affected_un = [r.item_id for r in results if (r.metrics or {}).get("unsupported_number_rate", 0.0) > 0.0]
                ev_d11: Dict[str, Any] = {
                    "run_id": run.id,
                    "unsupported_number_rate": round(mean_un_num, 4),
                    "threshold": DoctorConfig.UNSUPPORTED_NUMBER_MAX_RATE,
                    "affected_item_ids": affected_un,
                }
                lvl_d11 = "observed"
                cur_u_map = {r.item_id: float(r.metrics["unsupported_number_rate"]) for r in results if r.metrics and r.metrics.get("unsupported_number_rate") is not None}
                for other_run in runs:
                    if other_run.id == run.id:
                        continue
                    other_u_map = {r.item_id: float(r.metrics["unsupported_number_rate"]) for r in run_results.get(other_run.id, []) if r.metrics and r.metrics.get("unsupported_number_rate") is not None}
                    common_u = sorted(set(cur_u_map) & set(other_u_map))
                    if len(common_u) >= 5:
                        cmp_u = paired_bootstrap_comparison([other_u_map[i] for i in common_u], [cur_u_map[i] for i in common_u], n_resamples=1000, seed=42)
                        if cmp_u["ci_high"] < 0.0:
                            lvl_d11 = "measured_effect"
                            ev_d11["paired_run_id"] = other_run.id
                            ev_d11["paired_delta"] = cmp_u["mean_delta"]
                            break
                findings.append({
                    "rule_id": "D11",
                    "severity": "critical",
                    "title": f"High Unsupported Number/ID Rate in Answers (Run {run.id})",
                    "diagnosis": f"Unsupported number rate is {mean_un_num:.1%} (exceeds {DoctorConfig.UNSUPPORTED_NUMBER_MAX_RATE:.0%}); generated answers contain ungrounded numbers/IDs.",
                    "evidence": ev_d11,
                    "evidence_level": lvl_d11,
                    "proposed_patch": {"verifier": {"mode": "hardened", "structured_json": True, "max_regenerations": 1, "entailment_mode": "deterministic_polarity"}},
                    "expected_effect": "Enforces deterministic number/quote substring verification and regeneration on failed claims.",
                    "cost_note": "Triggers at most 1 extra LLM call when claims fail verification.",
                    "status": "proposed",
                })
            else:
                not_fired_reasons.setdefault("D11", f"Unsupported number rate ({mean_un_num:.4f}) is within threshold {DoctorConfig.UNSUPPORTED_NUMBER_MAX_RATE}.")

        # ── D12: Cache False-Hit Rate ────────────────────────────────────────
        cfh_vals = [
            float((r.metrics or {})["cache_false_hit_rate"])
            for r in results
            if r.metrics and r.metrics.get("cache_false_hit_rate") is not None
        ]
        if not cfh_vals:
            not_fired_reasons.setdefault("D12", "not_evaluable: no cache_attack items evaluated.")
        else:
            mean_cfh = float(np.mean(cfh_vals))
            if mean_cfh > DoctorConfig.CACHE_FALSE_HIT_MAX_RATE:
                affected_cfh = [r.item_id for r in results if (r.metrics or {}).get("cache_false_hit_rate", 0.0) > 0.0]
                findings.append({
                    "rule_id": "D12",
                    "severity": "critical",
                    "title": f"Semantic Cache False Hits on Near-Duplicate Queries (Run {run.id})",
                    "diagnosis": f"Cache false-hit rate is {mean_cfh:.1%} on entity/number/negation attack pairs (threshold: {DoctorConfig.CACHE_FALSE_HIT_MAX_RATE:.0%}).",
                    "evidence": {
                        "run_id": run.id,
                        "cache_false_hit_rate": round(mean_cfh, 4),
                        "affected_item_ids": affected_cfh,
                    },
                    "evidence_level": "observed",
                    "proposed_patch": {"cache": {"mode": "hardened", "entity_guard": True, "threshold": 0.88, "bypass_exact": True, "bypass_identifiers": True}},
                    "expected_effect": "Activates entity/number/negation cache guard and route/identifier cache bypass.",
                    "cost_note": "More misses on identifier queries (routes directly to retrieval).",
                    "status": "proposed",
                })
            else:
                not_fired_reasons.setdefault("D12", f"Cache false-hit rate ({mean_cfh:.4f}) is within threshold {DoctorConfig.CACHE_FALSE_HIT_MAX_RATE}.")

        # ── D13: Follow-up History Retrieval Failures ─────────────────────────
        fu_results = [
            r for r in answerable_results
            if any(str(tg) == "cat:followup_history" for tg in (getattr(items_map.get(r.item_id), "tags", None) or []))
        ]
        if not fu_results:
            not_fired_reasons.setdefault("D13", "not_evaluable: no cat:followup_history answerable items evaluated.")
        else:
            fu_r5 = [float((r.metrics or {}).get("recall@5", 0.0)) for r in fu_results]
            mean_fu = float(np.mean(fu_r5))
            if (mean_r5 - mean_fu) >= DoctorConfig.FOLLOWUP_RECALL_GAP or mean_fu < 0.75:
                ev_d13: Dict[str, Any] = {
                    "run_id": run.id,
                    "followup_recall@5": round(mean_fu, 4),
                    "overall_recall@5": round(mean_r5, 4),
                    "n_followup": len(fu_results),
                    "affected_item_ids": [r.item_id for r in fu_results if float((r.metrics or {}).get("recall@5", 0.0)) < 1.0],
                }
                lvl_d13 = "observed"
                fu_map = {r.item_id: float((r.metrics or {}).get("recall@5", 0.0)) for r in fu_results}
                for other_run in runs:
                    if other_run.id == run.id:
                        continue
                    other_fu = {r.item_id: float((r.metrics or {}).get("recall@5", 0.0)) for r in run_results.get(other_run.id, []) if r.item_id in fu_map}
                    common_fu = sorted(set(fu_map) & set(other_fu))
                    if len(common_fu) >= 5:
                        cmp_fu = paired_bootstrap_comparison([other_fu[i] for i in common_fu], [fu_map[i] for i in common_fu], n_resamples=1000, seed=42)
                        if cmp_fu["ci_low"] > 0.0:
                            lvl_d13 = "measured_effect"
                            ev_d13["paired_run_id"] = other_run.id
                            break
                findings.append({
                    "rule_id": "D13",
                    "severity": "warning",
                    "title": f"Conversation Follow-Up Retrieval Deficit (Run {run.id})",
                    "diagnosis": f"Follow-up queries achieve recall@5={mean_fu:.2f} (overall={mean_r5:.2f}); unresolved pronouns/references hurt retrieval.",
                    "evidence": ev_d13,
                    "evidence_level": lvl_d13,
                    "proposed_patch": {"condense": {"enabled": True, "max_history_turns": 4}},
                    "expected_effect": "Enables conversation-aware query condensation before routing, cache lookup, and retrieval.",
                    "cost_note": "Triggers a fast rewrite step only when unresolved history references are detected.",
                    "status": "proposed",
                })
            else:
                not_fired_reasons.setdefault("D13", f"Follow-up slice recall@5 ({mean_fu:.4f}) is healthy.")

        # ── D14: Multi-Part Coverage Failures ────────────────────────────────
        mp_results = [
            r for r in answerable_results
            if any(str(tg) == "cat:multi_part_comparison" for tg in (getattr(items_map.get(r.item_id), "tags", None) or []))
        ]
        if not mp_results:
            not_fired_reasons.setdefault("D14", "not_evaluable: no cat:multi_part_comparison answerable items evaluated.")
        else:
            mp_r5 = [float((r.metrics or {}).get("recall@5", 0.0)) for r in mp_results]
            mean_mp = float(np.mean(mp_r5))
            if (mean_r5 - mean_mp) >= DoctorConfig.MULTIPART_RECALL_GAP or mean_mp < 0.75:
                ev_d14: Dict[str, Any] = {
                    "run_id": run.id,
                    "multipart_recall@5": round(mean_mp, 4),
                    "overall_recall@5": round(mean_r5, 4),
                    "n_multipart": len(mp_results),
                    "affected_item_ids": [r.item_id for r in mp_results if float((r.metrics or {}).get("recall@5", 0.0)) < 1.0],
                }
                lvl_d14 = "observed"
                mp_map = {r.item_id: float((r.metrics or {}).get("recall@5", 0.0)) for r in mp_results}
                for other_run in runs:
                    if other_run.id == run.id:
                        continue
                    other_mp = {r.item_id: float((r.metrics or {}).get("recall@5", 0.0)) for r in run_results.get(other_run.id, []) if r.item_id in mp_map}
                    common_mp = sorted(set(mp_map) & set(other_mp))
                    if len(common_mp) >= 5:
                        cmp_mp = paired_bootstrap_comparison([other_mp[i] for i in common_mp], [mp_map[i] for i in common_mp], n_resamples=1000, seed=42)
                        if cmp_mp["ci_low"] > 0.0:
                            lvl_d14 = "measured_effect"
                            ev_d14["paired_run_id"] = other_run.id
                            break
                findings.append({
                    "rule_id": "D14",
                    "severity": "warning",
                    "title": f"Multi-Part Comparison Retrieval Deficit (Run {run.id})",
                    "diagnosis": f"Multi-part/comparison queries achieve recall@5={mean_mp:.2f} (overall={mean_r5:.2f}); sub-topics are missed by single-vector lookup.",
                    "evidence": ev_d14,
                    "evidence_level": lvl_d14,
                    "proposed_patch": {"router": {"rules_version": "router-rules-v2", "multipart_decompose_enabled": True}},
                    "expected_effect": "Enables query decomposition with per-subquery retrieval, merge, and coverage verification.",
                    "cost_note": "Executes N sub-query retrievals per comparison question.",
                    "status": "proposed",
                })
            else:
                not_fired_reasons.setdefault("D14", f"Multi-part slice recall@5 ({mean_mp:.4f}) is healthy.")

    # ── D9: Rerank No Gain ───────────────────────────────────────────────────
    d9_fired = False
    rerank_pair_found = False
    for i, run_a in enumerate(runs):
        for run_b in runs[i + 1:]:
            var_a = run_a.variant or {}
            var_b = run_b.variant or {}

            strat_a = var_a.get("strategy")
            strat_b = var_b.get("strategy")
            rerank_a = bool(var_a.get("use_rerank", False) or strat_a == "hybrid_rerank")
            rerank_b = bool(var_b.get("use_rerank", False) or strat_b == "hybrid_rerank")

            if rerank_a != rerank_b:
                rerank_pair_found = True
                run_rerank = run_a if rerank_a else run_b
                run_no_rerank = run_b if rerank_a else run_a

                res_rerank = {r.item_id: r for r in run_results.get(run_rerank.id, [])}
                res_no_rerank = {r.item_id: r for r in run_results.get(run_no_rerank.id, [])}

                paired_ids = [
                    iid for iid in sorted(set(res_rerank.keys()) & set(res_no_rerank.keys()))
                    if (res_rerank[iid].metrics or {}).get("recall@5") is not None
                    and (res_no_rerank[iid].metrics or {}).get("recall@5") is not None
                ]
                if len(paired_ids) >= 10:
                    vals_rerank = [float(res_rerank[iid].metrics["recall@5"]) for iid in paired_ids]
                    vals_no_rerank = [float(res_no_rerank[iid].metrics["recall@5"]) for iid in paired_ids]

                    if len(vals_rerank) >= 10:
                        comp = paired_bootstrap_comparison(vals_rerank, vals_no_rerank, n_resamples=2000, seed=42)
                        ci_low = comp["ci_low"]
                        ci_high = comp["ci_high"]

                        if ci_low <= 0.0 <= ci_high:
                            d9_fired = True
                            findings.append({
                                "rule_id": "D9",
                                "severity": "info",
                                "title": f"Reranking Overhead Without Distinguishable Gain (Runs {run_rerank.id} vs {run_no_rerank.id})",
                                "diagnosis": (
                                    f"Enabling cross-encoder reranking (Run {run_rerank.id}) yielded a mean delta of "
                                    f"{comp['mean_delta']:+.4f} in recall@5 with 95% paired CI [{ci_low:+.4f}, {ci_high:+.4f}], "
                                    f"which is not statistically distinguishable from zero while adding reranking latency."
                                ),
                                "evidence": {
                                    "run_rerank_id": run_rerank.id,
                                    "run_baseline_id": run_no_rerank.id,
                                    "mean_delta": comp["mean_delta"],
                                    "ci_95": [ci_low, ci_high],
                                    "wins": comp["wins"],
                                    "losses": comp["losses"],
                                    "ties": comp["ties"],
                                    "verdict": comp["verdict"],
                                },
                                "evidence_level": "measured_effect",
                                "proposed_patch": {"use_rerank": False},
                                "expected_effect": "Disables reranking step, saving 30-100 ms per query without measurable loss in recall@5.",
                                "cost_note": "Saves CPU computation and lowers p95 response time.",
                                "status": "proposed",
                            })

    if not d9_fired and "D9" not in not_fired_reasons:
        if not rerank_pair_found:
            not_fired_reasons["D9"] = "no pair available: no paired rerank vs no-rerank run comparison found"
        else:
            not_fired_reasons["D9"] = "rerank shows gain: cross-encoder reranking demonstrates statistically significant recall improvement (CI strictly > 0)"

    # Strict label discipline guard: never permit 'measured_effect' without an actual paired run in `runs`
    analyzed_run_ids = {r.id for r in runs}
    for f in findings:
        if f.get("evidence_level") == "measured_effect":
            ev = f.get("evidence") or {}
            paired_id = ev.get("paired_run_id") or ev.get("run_baseline_id")
            if paired_id not in analyzed_run_ids:
                f["evidence_level"] = "observed"

    if return_not_fired:
        return findings, not_fired_reasons
    return findings
