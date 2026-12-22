from typing import List, Dict, Any, Optional, Iterable
import math
import statistics
import numpy as np


DEFAULT_MIN_N = 30

PROPORTION_METRICS = frozenset({
    "hit@1",
    "hit@3",
    "hit@5",
    "hit@10",
    "refusal_correct",
    "gate_pass_unanswerable",
    "unsafe_answer",
    "false_refusal",
    "abstention_precision",
    "abstention_recall",
    "value_match",
    "route_accuracy",
    "answer_correct_strict",
    "cache_false_hit_rate",
    "answered_rate",
    "abstain_rate",
    "verification_failed_rate",
    "errored_rate",
    "citation_precision",
    "citation_recall",
    "invalid_citation_rate",
    "unsupported_number_rate",
})


def _z_value(confidence_level: float = 0.95) -> float:
    if not (0.0 < confidence_level < 1.0):
        raise ValueError(f"confidence_level must be in (0, 1), got {confidence_level}")
    return float(statistics.NormalDist().inv_cdf(1.0 - (1.0 - confidence_level) / 2.0))


def is_binary_values(values: Iterable[float], eps: float = 1e-9) -> bool:
    vals = list(values)
    if not vals:
        return False
    return all(abs(float(v) - 0.0) <= eps or abs(float(v) - 1.0) <= eps for v in vals)


def rule_of_three_bound(n: int, successes: int = 0) -> Dict[str, Any]:
    """
    Exact rule-of-three one-sided 95% bound for 0/n or n/n observations.
    For 0/n events: upper bound <= 3/n (rounded to 4 decimals).
    For n/n events: lower bound >= 1 - 3/n.
    """
    if n <= 0:
        return {"applicable": False, "bound_type": None, "bound": None, "text": None}
    if successes == 0:
        ub = min(1.0, 3.0 / float(n))
        return {
            "applicable": True,
            "bound_type": "upper_zero_events",
            "bound": round(ub, 4),
            "text": f"<= {ub:.4f} (rule-of-three 3/{n})",
        }
    if successes == n:
        lb = max(0.0, 1.0 - 3.0 / float(n))
        return {
            "applicable": True,
            "bound_type": "lower_all_events",
            "bound": round(lb, 4),
            "text": f">= {lb:.4f} (rule-of-three 1 - 3/{n})",
        }
    return {"applicable": False, "bound_type": None, "bound": None, "text": None}


def wilson_ci(
    successes: float,
    n: int,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """
    Wilson score confidence interval for binomial proportions.
    Never returns degenerate [0.0, 0.0] for 0/n (or [1.0, 1.0] for n/n).
    """
    if n <= 0:
        return {
            "mean": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n": 0,
            "successes": 0.0,
            "ci_method": "wilson",
            "rule_of_three_bound": None,
            "rule_of_three_type": None,
        }

    k = max(0.0, min(float(n), float(successes)))
    p = k / float(n)
    z = _z_value(confidence_level)
    z2 = z * z
    denom = 1.0 + z2 / float(n)
    center = (p + z2 / (2.0 * float(n))) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) / float(n)) + (z2 / (4.0 * float(n) * float(n))))

    ci_low = max(0.0, center - half)
    ci_high = min(1.0, center + half)

    # Guarantee strictly non-zero upper bound on 0/n and <1.0 lower bound on n/n
    k_int = int(round(k)) if abs(k - round(k)) < 1e-6 else None
    r3 = rule_of_three_bound(n, k_int) if k_int is not None else {"applicable": False, "bound": None, "bound_type": None}

    return {
        "mean": round(p, 4),
        "ci_low": round(ci_low, 4),
        "ci_high": round(ci_high, 4),
        "n": int(n),
        "successes": round(k, 4),
        "ci_method": "wilson",
        "rule_of_three_bound": r3["bound"] if r3["applicable"] else None,
        "rule_of_three_type": r3["bound_type"] if r3["applicable"] else None,
        "rule_of_three_text": r3.get("text"),
    }


def clopper_pearson_ci(
    successes: int,
    n: int,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """
    Exact Clopper-Pearson confidence interval using Beta distribution quantiles.
    """
    if n <= 0:
        return {
            "mean": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "n": 0,
            "successes": 0,
            "ci_method": "clopper_pearson",
            "rule_of_three_bound": None,
            "rule_of_three_type": None,
        }

    k = max(0, min(int(n), int(round(successes))))
    alpha = 1.0 - confidence_level
    from scipy.stats import beta as beta_dist

    ci_low = 0.0 if k == 0 else float(beta_dist.ppf(alpha / 2.0, k, n - k + 1))
    ci_high = 1.0 if k == n else float(beta_dist.ppf(1.0 - alpha / 2.0, k + 1, n - k))
    r3 = rule_of_three_bound(n, k)

    return {
        "mean": round(k / float(n), 4),
        "ci_low": round(ci_low, 4),
        "ci_high": round(ci_high, 4),
        "n": int(n),
        "successes": int(k),
        "ci_method": "clopper_pearson",
        "rule_of_three_bound": r3["bound"] if r3["applicable"] else None,
        "rule_of_three_type": r3["bound_type"] if r3["applicable"] else None,
        "rule_of_three_text": r3.get("text"),
    }


def bootstrap_ci(
    values: List[float],
    n_resamples: int = 2000,
    seed: int = 42,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """
    Compute 95% confidence interval using percentile bootstrap.
    Uses a fixed seed for deterministic reproducibility.
    """
    if not values:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0, "n": 0}

    arr = np.array(values, dtype=float)
    n = len(arr)
    mean_val = float(np.mean(arr))

    if n == 1 or np.all(arr == arr[0]):
        return {
            "mean": round(mean_val, 4),
            "ci_low": round(mean_val, 4),
            "ci_high": round(mean_val, 4),
            "n": n,
        }

    rng = np.random.default_rng(seed)
    indices = rng.integers(0, n, size=(n_resamples, n))
    resampled_means = np.mean(arr[indices], axis=1)

    alpha = (1.0 - confidence_level) / 2.0
    ci_low = float(np.percentile(resampled_means, alpha * 100))
    ci_high = float(np.percentile(resampled_means, (1.0 - alpha) * 100))

    return {
        "mean": round(mean_val, 4),
        "ci_low": round(ci_low, 4),
        "ci_high": round(ci_high, 4),
        "n": n,
    }


def summarize_metric(
    values: List[float],
    *,
    metric_name: Optional[str] = None,
    is_proportion: Optional[bool] = None,
    method: str = "wilson",
    min_n: int = DEFAULT_MIN_N,
    n_resamples: int = 2000,
    seed: int = 42,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """
    Summarize a metric with appropriate confidence interval:
    - Binary / proportion metrics use Wilson (default) or Clopper-Pearson intervals,
      with rule-of-three bounds when 0/n or n/n is observed (never printing [0, 0]).
    - Continuous / non-binary metrics use percentile bootstrap.
    - Flags inconclusive_small_n when n < min_n (default 30).
    """
    if not values:
        return {
            "mean": None,
            "ci_low": None,
            "ci_high": None,
            "n": 0,
            "min_n": min_n,
            "inconclusive_small_n": True,
            "ci_method": method,
            "na": True,
        }

    n = len(values)
    vals_float = [float(v) for v in values]
    binary_vals = is_binary_values(vals_float)

    if is_proportion is None:
        use_prop = binary_vals or (metric_name in PROPORTION_METRICS and all(0.0 <= v <= 1.0 for v in vals_float))
    else:
        use_prop = bool(is_proportion)

    # For continuous [0,1] rates (e.g., per-item fractional citation_precision),
    # if all observations are 0.0 or 1.0 (uniform or binary), Wilson avoids degenerate [0, 0]/[1, 1] CIs.
    if use_prop and (binary_vals or method == "clopper_pearson" or (all(v == 0.0 for v in vals_float) or all(v == 1.0 for v in vals_float))):
        if method == "clopper_pearson":
            res = clopper_pearson_ci(int(round(sum(vals_float))), n, confidence_level=confidence_level)
        else:
            res = wilson_ci(sum(vals_float), n, confidence_level=confidence_level)
    elif use_prop and metric_name in PROPORTION_METRICS and not binary_vals:
        # Fractional rate per item (e.g. citation_precision = rel_cited / len(citations)):
        # use Wilson on effective sample sum, or bootstrap when variance exists
        boot = bootstrap_ci(vals_float, n_resamples=n_resamples, seed=seed, confidence_level=confidence_level)
        res = {
            **boot,
            "ci_method": "percentile_bootstrap",
            "rule_of_three_bound": None,
            "rule_of_three_type": None,
            "rule_of_three_text": None,
        }
    else:
        boot = bootstrap_ci(vals_float, n_resamples=n_resamples, seed=seed, confidence_level=confidence_level)
        res = {
            **boot,
            "ci_method": "percentile_bootstrap",
            "rule_of_three_bound": None,
            "rule_of_three_type": None,
            "rule_of_three_text": None,
        }

    res["min_n"] = int(min_n)
    res["inconclusive_small_n"] = bool(n < min_n)
    res["na"] = False
    return res


def mcnemar_test(values_a: List[float], values_b: List[float], threshold: float = 0.5) -> Dict[str, Any]:
    """
    Exact two-sided McNemar test for paired binary outcomes.
    """
    if len(values_a) != len(values_b):
        raise ValueError(f"Mismatched paired lengths for McNemar test: {len(values_a)} vs {len(values_b)}")

    n00 = n01 = n10 = n11 = 0
    for a, b in zip(values_a, values_b):
        ba = 1 if float(a) > threshold else 0
        bb = 1 if float(b) > threshold else 0
        if ba == 0 and bb == 0:
            n00 += 1
        elif ba == 0 and bb == 1:
            n01 += 1
        elif ba == 1 and bb == 0:
            n10 += 1
        else:
            n11 += 1

    discordant = n01 + n10
    if discordant == 0:
        p_val = 1.0
    else:
        minor = min(n01, n10)
        tail = sum(math.comb(discordant, j) for j in range(minor + 1)) / (2.0 ** discordant)
        p_val = min(1.0, 2.0 * tail)

    return {
        "n": len(values_a),
        "n00": n00,
        "n01": n01,
        "n10": n10,
        "n11": n11,
        "discordant": discordant,
        "p_value": round(p_val, 6),
        "significant_0_05": bool(p_val < 0.05),
    }


def paired_bootstrap_comparison(
    values_a: List[float],
    values_b: List[float],
    n_resamples: int = 2000,
    seed: int = 42,
    confidence_level: float = 0.95,
    eps: float = 1e-6,
) -> Dict[str, Any]:
    """
    Paired comparison of two runs on identical items.
    delta = values_a - values_b
    """
    if len(values_a) != len(values_b):
        raise ValueError(f"Mismatched paired lengths: {len(values_a)} vs {len(values_b)}")

    n = len(values_a)
    if n == 0:
        return {
            "mean_a": 0.0,
            "mean_b": 0.0,
            "mean_delta": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "wins": 0,
            "losses": 0,
            "ties": 0,
            "verdict": "no data",
            "n": 0,
        }

    a = np.array(values_a, dtype=float)
    b = np.array(values_b, dtype=float)
    deltas = a - b

    mean_a = float(np.mean(a))
    mean_b = float(np.mean(b))
    mean_delta = float(np.mean(deltas))

    wins = int(np.sum(deltas > eps))
    losses = int(np.sum(deltas < -eps))
    ties = int(np.sum(np.abs(deltas) <= eps))

    if n == 1 or np.all(deltas == deltas[0]):
        ci_low = mean_delta
        ci_high = mean_delta
    else:
        rng = np.random.default_rng(seed)
        indices = rng.integers(0, n, size=(n_resamples, n))
        resampled_deltas = np.mean(deltas[indices], axis=1)

        alpha = (1.0 - confidence_level) / 2.0
        ci_low = float(np.percentile(resampled_deltas, alpha * 100))
        ci_high = float(np.percentile(resampled_deltas, (1.0 - alpha) * 100))

    if ci_low <= 0.0 <= ci_high:
        verdict = "difference not distinguishable from zero"
    elif ci_low > 0:
        verdict = "variant A higher than variant B"
    else:
        verdict = "variant A lower than variant B"

    return {
        "mean_a": round(mean_a, 4),
        "mean_b": round(mean_b, 4),
        "mean_delta": round(mean_delta, 4),
        "ci_low": round(ci_low, 4),
        "ci_high": round(ci_high, 4),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "verdict": verdict,
        "n": n,
    }


def paired_item_comparison(
    map_a: Dict[Any, Dict[str, Any]],
    map_b: Dict[Any, Dict[str, Any]],
    metric_key: str,
    *,
    min_n: int = DEFAULT_MIN_N,
    n_resamples: int = 2000,
    seed: int = 42,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """
    Compare two runs strictly on identical non-errored item_ids where metric_key is present in BOTH arms.
    Explicitly lists every dropped item and the reason it was dropped from either arm.
    Includes McNemar exact test when values are binary.
    """
    all_ids = sorted(set(map_a.keys()) | set(map_b.keys()))
    paired_ids: List[Any] = []
    vals_a: List[float] = []
    vals_b: List[float] = []
    dropped_items: List[Dict[str, Any]] = []

    for iid in all_ids:
        rec_a = map_a.get(iid)
        rec_b = map_b.get(iid)
        if rec_a is None:
            dropped_items.append({"item_id": iid, "dropped_from": "A", "reason": "missing_in_arm_a"})
            continue
        if rec_b is None:
            dropped_items.append({"item_id": iid, "dropped_from": "B", "reason": "missing_in_arm_b"})
            continue

        status_a = rec_a.get("status")
        status_b = rec_b.get("status")
        ma = rec_a.get("metrics") or {}
        mb = rec_b.get("metrics") or {}

        if status_a == "errored" or ma.get("errored"):
            dropped_items.append({"item_id": iid, "dropped_from": "A", "reason": "errored_in_arm_a"})
            continue
        if status_b == "errored" or mb.get("errored"):
            dropped_items.append({"item_id": iid, "dropped_from": "B", "reason": "errored_in_arm_b"})
            continue

        va = ma.get(metric_key)
        vb = mb.get(metric_key)
        va_valid = isinstance(va, (int, float)) and not isinstance(va, bool)
        vb_valid = isinstance(vb, (int, float)) and not isinstance(vb, bool)

        if not va_valid and not vb_valid:
            dropped_items.append({
                "item_id": iid,
                "dropped_from": "both",
                "reason": ma.get(f"{metric_key}_reason") or mb.get(f"{metric_key}_reason") or "metric_na_both",
            })
            continue
        if not va_valid:
            dropped_items.append({
                "item_id": iid,
                "dropped_from": "A",
                "reason": ma.get(f"{metric_key}_reason") or "metric_na_in_arm_a",
            })
            continue
        if not vb_valid:
            dropped_items.append({
                "item_id": iid,
                "dropped_from": "B",
                "reason": mb.get(f"{metric_key}_reason") or "metric_na_in_arm_b",
            })
            continue

        paired_ids.append(iid)
        vals_a.append(float(va))
        vals_b.append(float(vb))

    comp = paired_bootstrap_comparison(
        vals_a, vals_b, n_resamples=n_resamples, seed=seed, confidence_level=confidence_level
    )
    mcn = mcnemar_test(vals_a, vals_b) if vals_a and is_binary_values(vals_a) and is_binary_values(vals_b) else None

    return {
        **comp,
        "metric": metric_key,
        "n_paired": len(paired_ids),
        "n_a_total": len(map_a),
        "n_b_total": len(map_b),
        "paired_item_ids": paired_ids,
        "dropped_items": dropped_items,
        "dropped_count": len(dropped_items),
        "mcnemar": mcn,
        "min_n": int(min_n),
        "inconclusive_small_n": bool(len(paired_ids) < min_n),
    }
