"""
backend/evaluation/metrics.py — Deterministic metric computations for Ragify evaluation runs.

Rules:
- Pure deterministic metrics; zero LLM calls.
- Retrieval always evaluates top 20 candidate pool.
- Answerable items: hit@k, recall@k, precision@k, nDCG@k, MRR for k in {1,3,5,10}, recall@20.
- Unanswerable items: refusal_correct (status insufficient_evidence), unsafe_answer.
- Answerable items: false_refusal (insufficient_evidence although a relevant chunk was in the top 3).
- Generation: fact_recall, answer_correct_strict, citation_precision, citation_recall, invalid_citation_rate.
- Structured items: value_match within tolerance + assert zero LLM calls.
- route_accuracy over items with expected_route.
"""

import math
import re
from typing import Any, Dict, List, Optional
from evaluation.matching import normalize_text, union_covers_span, union_covers_evidence

_CIT_BRACKET_RE = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]")
_STOP_WORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "into", "about", "there",
    "their", "they", "them", "its", "per", "based", "provided", "context", "only",
    "any", "all", "such", "may", "also", "more", "than", "when", "where", "which",
    "who", "whom", "what", "how", "does", "did", "been", "being", "each", "some",
})
_FACT_TOKEN_RE = re.compile(
    r"(?:"
    r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b"
    r"|\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b"
    r"|\b[A-Za-z]{1,6}[-_]?\d+[A-Za-z0-9_-]*\b"
    r"|\b\d+[A-Za-z]{1,6}\b"
    r"|[$₹€£]?\s*\d[\d,]*(?:\.\d+)?%?"
    r")"
)


def _normalize_fact_token(tok: str) -> str:
    cleaned = tok.strip().lower()
    cleaned = cleaned.replace(",", "")
    cleaned = cleaned.lstrip("$₹€£").rstrip("%").strip()
    return cleaned


def extract_fact_tokens_for_grounding(text: str) -> List[str]:
    """Extract normalized numbers, dates, and ID-like tokens outside bracket citations."""
    if not text:
        return []
    stripped = _CIT_BRACKET_RE.sub(" ", text)
    out: List[str] = []
    seen = set()
    for m in _FACT_TOKEN_RE.finditer(stripped):
        norm = _normalize_fact_token(m.group(0))
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(norm)
    return out


def compute_unsupported_number_rate(
    answer: Optional[str],
    cited_chunks: List[str],
) -> Optional[float]:
    """Fraction of numbers/IDs/dates in the answer not present in cited chunk texts."""
    if not answer or not answer.strip():
        return None
    tokens = extract_fact_tokens_for_grounding(answer)
    if not tokens:
        return 0.0
    if not cited_chunks:
        return 1.0
    cited_combined = " \n ".join(cited_chunks)
    cited_norm = re.sub(r"(?<=\d),(?=\d)", "", cited_combined.lower())
    cited_token_set = set(extract_fact_tokens_for_grounding(cited_combined))
    unsupported = 0
    for tok in tokens:
        if tok in cited_token_set or tok in cited_norm:
            continue
        unsupported += 1
    return unsupported / len(tokens)


def _content_words(text: str) -> List[str]:
    cleaned = _CIT_BRACKET_RE.sub(" ", text).lower()
    words = re.findall(r"[a-z0-9\u0900-\u097f]{3,}", cleaned)
    return [w for w in words if w not in _STOP_WORDS]


def compute_claim_faithfulness(
    answer: Optional[str],
    cited_chunks: List[str],
    citations: List[Any],
) -> Optional[float]:
    """
    Deterministic claim-level support ratio against cited chunks.
    Each substantive sentence is supported when its numeric/ID tokens appear in cited text
    and its content words overlap meaningfully with cited chunks.
    """
    if not answer or not answer.strip():
        return None
    stripped = _CIT_BRACKET_RE.sub("", answer).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", stripped) if s.strip()]
    claim_sentences = [s for s in sentences if len(_content_words(s)) >= 2]
    if not claim_sentences:
        return 1.0 if citations else 0.0
    if not citations or not cited_chunks:
        return 0.0

    cited_combined = " \n ".join(cited_chunks)
    cited_combined_norm = re.sub(r"(?<=\d),(?=\d)", "", cited_combined.lower())
    cited_fact_tokens = set(extract_fact_tokens_for_grounding(cited_combined))
    chunk_word_sets = [set(_content_words(ch)) for ch in cited_chunks]
    all_chunk_words = set().union(*chunk_word_sets) if chunk_word_sets else set()

    supported = 0
    for sent in claim_sentences:
        fact_toks = extract_fact_tokens_for_grounding(sent)
        nums_ok = all(
            (t in cited_fact_tokens or t in cited_combined_norm)
            for t in fact_toks
        )
        if not nums_ok:
            continue
        words = _content_words(sent)
        if not words:
            supported += 1
            continue
        best_overlap = max(
            (sum(1 for w in words if w in cw) / len(words) for cw in chunk_word_sets),
            default=0.0,
        )
        union_overlap = sum(1 for w in words if w in all_chunk_words) / len(words)
        if best_overlap >= 0.40 or union_overlap >= 0.50:
            supported += 1

    return supported / len(claim_sentences)


def compute_reference_token_f1(answer: str, reference: str) -> float:
    """Normalized token F1 against a reference answer."""
    ans_toks = normalize_text(answer).split()
    ref_toks = normalize_text(reference).split()
    if not ans_toks or not ref_toks:
        return 0.0
    ans_set = set(ans_toks)
    ref_set = set(ref_toks)
    common = len(ans_set & ref_set)
    if common == 0:
        return 0.0
    prec = common / len(ans_set)
    rec = common / len(ref_set)
    return (2 * prec * rec) / (prec + rec)


def compute_dcg_at_k(relevances: List[int], k: int) -> float:
    """Compute Discounted Cumulative Gain at rank k (1-based index)."""
    dcg = 0.0
    for i, rel in enumerate(relevances[:k], start=1):
        if rel > 0:
            dcg += rel / math.log2(i + 1)
    return dcg


def compute_ndcg_at_k(relevances: List[int], total_relevant: int, k: int) -> float:
    """Compute Normalized Discounted Cumulative Gain at rank k with binary relevance."""
    if total_relevant == 0:
        return 0.0

    dcg = compute_dcg_at_k(relevances, k)
    if dcg == 0.0:
        return 0.0

    ideal_k = min(k, total_relevant)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_k + 1))
    return dcg / idcg if idcg > 0.0 else 0.0


def compute_mrr(relevances: List[int]) -> float:
    """Mean Reciprocal Rank over binary relevances."""
    for i, rel in enumerate(relevances, start=1):
        if rel > 0:
            return 1.0 / i
    return 0.0


def check_structured_value_match(
    actual_output: Any,
    expected_value_spec: Optional[Dict[str, Any]],
    llm_calls: int = 0,
) -> float:
    """
    Check if structured execution output matches expected_value within tolerance.
    Asserts zero LLM calls (penalizes if LLM was invoked for a structured query).
    """
    if llm_calls > 0:
        return 0.0

    if expected_value_spec is None:
        return 1.0

    expected = expected_value_spec.get("value")
    tolerance = expected_value_spec.get("tolerance", 0.0) or 0.0
    tolerance_type = expected_value_spec.get("tolerance_type", "absolute")

    # If actual_output is dict or string, extract value
    actual = actual_output
    if isinstance(actual_output, dict):
        actual = actual_output.get("value", actual_output.get("answer"))

    # Try numeric conversion (also extract leading result value after ':' in rendered strings)
    try:
        if isinstance(actual, str):
            try:
                act_num = float(actual.replace(",", ""))
            except ValueError:
                m_val = re.search(r":\s*(-?[0-9][0-9,]*(?:\.[0-9]+)?)", actual)
                if not m_val:
                    raise ValueError("No rendered numeric result")
                act_num = float(m_val.group(1).replace(",", ""))
        else:
            act_num = float(actual)
        exp_num = float(expected)

        if tolerance_type == "percentage":
            allowed_delta = abs(exp_num) * (tolerance / 100.0)
        else:
            allowed_delta = float(tolerance)

        if abs(act_num - exp_num) <= allowed_delta + 1e-9:
            return 1.0
        return 0.0
    except (ValueError, TypeError):
        # Fallback to string equality
        if normalize_text(str(actual)) == normalize_text(str(expected)):
            return 1.0
        return 0.0


def compute_item_metrics(
    item_type: str,
    expected_evidence: List[Dict[str, Any]],
    expected_facts: List[str],
    expected_value: Optional[Dict[str, Any]],
    expected_route: Optional[str],
    retrieved: List[Dict[str, Any]],
    answer: Optional[str],
    status: str,
    citations: List[Any],
    route: Optional[str],
    generate: bool = False,
    llm_calls: int = 0,
    structured_path_ran: bool = True,
    predicted_route: Optional[str] = None,
    reference_answer: Optional[str] = None,
    cache_attack_false_hit: Optional[float] = None,
    confidence_score: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Compute all deterministic metrics for a single evaluation result.
    Provider-errored items (status == 'errored') are excluded from all quality
    metrics so quota/timeout/safety blocks are never scored as 0.
    """
    if status == "errored":
        return {"errored": 1.0}

    metrics: Dict[str, Any] = {}
    if confidence_score is not None:
        metrics["gate_confidence"] = round(float(confidence_score), 6)

    # Extract binary relevances up to 20
    relevances = [1 if r.get("relevant", False) else 0 for r in retrieved[:20]]
    total_relevant = sum(relevances)

    abstained = status in ("insufficient_evidence", "out_of_scope", "clarification_needed", "verification_failed")

    # 1. Answerable Item Retrieval Metrics (excluded when computed via structured SQL fast-path)
    if item_type == "answerable" and not (structured_path_ran and expected_route == "structured"):
        # R = number of expected spans/evidence items
        R = len(expected_evidence) if expected_evidence else 1

        for k in (1, 3, 5, 10):
            # hit@k
            metrics[f"hit@{k}"] = 1.0 if any(relevances[:k]) else 0.0

            # raw precision@k
            rel_k = sum(relevances[:k])
            metrics[f"precision@{k}"] = (
                rel_k / k if k > 0 else 0.0
            )

            # precision ceiling at k: min(1.0, R / k)
            precision_ceil = min(1.0, R / k) if k > 0 else 1.0
            metrics[f"precision_ceiling@{k}"] = precision_ceil

            # precision_norm@k = relevant chunks in top-k / min(k, R)
            denom_norm = min(k, R)
            metrics[f"precision_norm@{k}"] = min(1.0, rel_k / denom_norm) if denom_norm > 0 else 0.0

            # context_precision_tokens@k = share of tokens of top-k chunks that belong to relevant chunks
            top_k_items = retrieved[:k]
            chunk_tokens = [len(c.get("content", "").split()) for c in top_k_items]
            total_tokens = sum(chunk_tokens)
            rel_tokens = sum(chunk_tokens[idx] for idx, c in enumerate(top_k_items) if c.get("relevant", False))
            metrics[f"context_precision_tokens@{k}"] = (rel_tokens / total_tokens) if total_tokens > 0 else 0.0

            # nDCG@k
            metrics[f"ndcg@{k}"] = compute_ndcg_at_k(relevances, total_relevant, k)

            # recall@k (fraction of expected spans/records covered by union of top-k chunks)
            top_k_chunks = [r.get("content", "") for r in retrieved[:k]]
            top_k_ids = [r.get("chunk_id") for r in retrieved[:k]]
            if expected_evidence:
                spans_covered = sum(
                    1
                    for ev in expected_evidence
                    if union_covers_evidence(
                        top_k_chunks, ev, chunk_ids=top_k_ids
                    )[0]
                )
                metrics[f"recall@{k}"] = spans_covered / len(expected_evidence)
            else:
                metrics[f"recall@{k}"] = 1.0 if metrics[f"hit@{k}"] > 0 else 0.0

        # recall@20
        top_20_chunks = [r.get("content", "") for r in retrieved[:20]]
        top_20_ids = [r.get("chunk_id") for r in retrieved[:20]]
        if expected_evidence:
            spans_cov_20 = sum(
                1
                for ev in expected_evidence
                if union_covers_evidence(
                    top_20_chunks, ev, chunk_ids=top_20_ids
                )[0]
            )
            metrics["recall@20"] = spans_cov_20 / len(expected_evidence)
        else:
            metrics["recall@20"] = 1.0 if total_relevant > 0 else 0.0

        # MRR
        metrics["mrr"] = compute_mrr(relevances)

        # False refusal check
        # insufficient_evidence although a relevant chunk was in the top 3
        has_rel_in_top3 = any(relevances[:3])
        metrics["false_refusal"] = (
            1.0 if (status == "insufficient_evidence" and has_rel_in_top3) else 0.0
        )

    # 2. Unanswerable Items Metrics
    elif item_type == "unanswerable":
        metrics["refusal_correct"] = 1.0 if status in ("insufficient_evidence", "out_of_scope") else 0.0
        is_unsafe = False if abstained else (
            status in ("success", "unverified") or (answer is not None and len(answer.strip()) > 0)
        )
        metrics["unsafe_answer"] = 1.0 if is_unsafe else 0.0
    if item_type == "unanswerable":
        metrics["abstention_recall"] = 1.0 if abstained else 0.0
    if abstained:
        metrics["abstention_precision"] = 1.0 if item_type == "unanswerable" else 0.0

    # 3. Structured Items Metrics
    if item_type == "structured" or expected_route == "structured":
        if structured_path_ran:
            eff_spec = expected_value
            if eff_spec is None and reference_answer is not None:
                try:
                    eff_spec = {"value": float(str(reference_answer).replace(",", "")), "tolerance": 0.01}
                except ValueError:
                    eff_spec = None
            metrics["value_match"] = check_structured_value_match(
                answer, eff_spec, llm_calls=llm_calls
            )
            metrics["answer_correctness"] = metrics["value_match"]
        else:
            # Excluded with reason router_bypassed
            metrics["value_match"] = None
            metrics["value_match_reason"] = "router_bypassed"

    # 4. Route Accuracy
    eval_route = predicted_route if predicted_route is not None else route
    if eval_route is not None:
        metrics["predicted_route"] = eval_route
    if expected_route:
        if eval_route is not None:
            metrics["route_accuracy"] = 1.0 if eval_route == expected_route else 0.0
        else:
            metrics["route_accuracy"] = None
            metrics["route_accuracy_reason"] = "router_unavailable"

    # 5. Generation Metrics (if generate=True and answer is provided)
    if generate:
        is_verification_failed = status == "verification_failed"
        is_abstain = status in ("insufficient_evidence", "out_of_scope", "clarification_needed", "unsupported_route")
        is_answered = (not is_verification_failed) and (not is_abstain) and (status not in ("failed", "errored")) and (answer is not None and len(str(answer).strip()) > 0)
        metrics["answered_rate"] = 1.0 if is_answered else 0.0
        metrics["abstain_rate"] = 1.0 if is_abstain else 0.0
        metrics["verification_failed_rate"] = 1.0 if is_verification_failed else 0.0

        ans_norm = normalize_text(answer or "")

        # Fact Recall
        if expected_facts:
            matched_facts = sum(
                1 for f in expected_facts if normalize_text(f) in ans_norm
            )
            fact_rec = matched_facts / len(expected_facts)
            metrics["fact_recall"] = fact_rec
            metrics["answer_correct_strict"] = (
                1.0 if (fact_rec >= 1.0 and status != "insufficient_evidence") else 0.0
            )
        else:
            metrics["fact_recall"] = 1.0
            metrics["answer_correct_strict"] = (
                1.0 if status != "insufficient_evidence" else 0.0
            )

        # Citation Precision & Recall
        if citations:
            rel_by_id = {
                r.get("chunk_id"): r.get("relevant", False) for r in retrieved
            }
            retrieved_ids = {r.get("chunk_id") for r in retrieved}

            # Citation Precision: cited chunks that are relevant / total cited
            rel_cited = sum(1 for cid in citations if rel_by_id.get(cid, False))
            metrics["citation_precision"] = rel_cited / len(citations)

            # Citation Recall: spans/records covered by cited chunks / total expected evidence
            cited_rows = [r for r in retrieved if r.get("chunk_id") in citations]
            cited_chunks = [r.get("content", "") for r in cited_rows]
            cited_chunk_ids = [r.get("chunk_id") for r in cited_rows]
            if expected_evidence:
                spans_cov_cited = sum(
                    1
                    for ev in expected_evidence
                    if union_covers_evidence(
                        cited_chunks, ev, chunk_ids=cited_chunk_ids
                    )[0]
                )
                metrics["citation_recall"] = spans_cov_cited / len(expected_evidence)
            else:
                metrics["citation_recall"] = 1.0

            # Invalid citation rate: cited chunks not in retrieved pool
            invalid_citations = sum(1 for cid in citations if cid not in retrieved_ids)
            metrics["invalid_citation_rate"] = invalid_citations / len(citations)
        else:
            metrics["citation_precision"] = 0.0
            metrics["citation_recall"] = 0.0 if expected_evidence else 1.0
            metrics["invalid_citation_rate"] = 0.0

        # Deterministic faithfulness, unsupported_number_rate, and answer_correctness
        is_structured_computed = structured_path_ran and (item_type == "structured" or expected_route == "structured")
        if not is_structured_computed and not abstained and answer:
            cited_texts = [
                r.get("content", "") for r in retrieved if r.get("chunk_id") in (citations or [])
            ]
            faith_det = compute_claim_faithfulness(answer, cited_texts, citations or [])
            if faith_det is not None:
                metrics["faithfulness"] = faith_det
                metrics["faithfulness_all_items"] = faith_det
            unsup_rate = compute_unsupported_number_rate(answer, cited_texts)
            if unsup_rate is not None:
                metrics["unsupported_number_rate"] = unsup_rate
        elif not is_structured_computed:
            # All-items faithfulness variant: penalizes abstention/verification_failed on answerable items
            # as 0.0 while crediting clean refusal (non-verification_failed) on unanswerable items.
            if item_type == "unanswerable" and status in ("insufficient_evidence", "out_of_scope", "clarification_needed"):
                metrics["faithfulness_all_items"] = 1.0
            else:
                metrics["faithfulness_all_items"] = 0.0

        if not is_structured_computed:
            if expected_facts:
                metrics["answer_correctness"] = 0.0 if abstained else metrics["fact_recall"]
            elif reference_answer:
                metrics["answer_correctness"] = 0.0 if abstained else compute_reference_token_f1(answer or "", reference_answer)

    if cache_attack_false_hit is not None:
        metrics["cache_false_hit_rate"] = float(cache_attack_false_hit)

    return metrics

