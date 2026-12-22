"""
retrieval/decompose.py — Phase H6 Multi-Part & Comparison Query Decomposition (F6).

Splits comparison/multi-part queries into atomic sub-queries, validates that the union
of sub-queries covers the original query's content terms, retrieves & reranks per
sub-query, merges & deduplicates chunks fairly, and runs a per-sub-query evidence
coverage check so missing parts are explicitly reported instead of guessed.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

import config
from retrieval.filters import RetrievalFilters
from retrieval.pipeline import execute_pipeline

logger = logging.getLogger(__name__)

_DECOMPOSE_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "what", "which", "who",
    "when", "where", "how", "why", "both", "between", "compare", "difference",
    "versus", "vs", "against", "and", "or", "of", "for", "in", "on", "to",
    "with", "from", "do", "does", "did", "per", "under", "about", "there",
})


def _content_tokens(text: str) -> Set[str]:
    return {
        t for t in re.findall(r"[a-zA-Z0-9_-]{2,}", (text or "").lower())
        if t not in _DECOMPOSE_STOPWORDS
    }


def _validate_union_coverage(original: str, sub_queries: List[str]) -> bool:
    orig_toks = _content_tokens(original)
    if not orig_toks:
        return bool(sub_queries)
    union_toks: Set[str] = set()
    for sq in sub_queries:
        union_toks |= _content_tokens(sq)
    covered_ratio = len(orig_toks & union_toks) / max(1, len(orig_toks))
    return covered_ratio >= 0.85


def decompose_question(
    question: str,
    max_subqueries: int = 4,
    llm_client: Optional[Any] = None,
    allow_llm_fallback: bool = False,
) -> Dict[str, Any]:
    """
    Deterministically decompose a multi-part or comparison question into atomic sub-queries.
    Validates union token coverage; falls back to `[question]` (or optional DECOMPOSE_MODEL if
    explicitly enabled) when splitting drops coverage or yields only one part.
    """
    q = (question or "").strip()
    if not q:
        return {
            "sub_queries": [],
            "decomposed": False,
            "method": "empty",
            "union_valid": True,
            "llm_calls_used": 0,
            "skipped_reason": "empty",
        }

    cap = max(2, int(max_subqueries or getattr(config, "MULTIPART_MAX_SUBQUERIES", 4)))
    sub_queries: List[str] = []
    method = "none"

    # Pattern 1: Multiple '?' or ';' sentences
    q_parts = [p.strip().rstrip("?").strip() for p in re.split(r"[?;]+", q) if len(p.strip()) >= 6]
    if len(q_parts) >= 2:
        sub_queries = q_parts[:cap]
        method = "punctuation_split"

    # Pattern 2: "... and <interrogative> ..."
    if not sub_queries:
        m_interr = re.split(
            r"\s+\band\s+(?=(?:what|when|where|which|who|how|why|does|do|is|are|can)\b)",
            q.rstrip("?"),
            maxsplit=cap - 1,
            flags=re.IGNORECASE,
        )
        if len(m_interr) >= 2:
            sub_queries = [p.strip() for p in m_interr if len(p.strip()) >= 5]
            method = "conjunction_interrogative"

    # Pattern 3: Compare <prefix> between <A> and <B> [tail]
    if not sub_queries:
        m_bet = re.match(
            r"^\s*(?:please\s+)?compare\s+(?:the\s+)?(?P<metric>.+?)\s+between\s+(?P<a>.+?)\s+and\s+(?P<b>[^?.!]+)[?.!]*$",
            q,
            re.IGNORECASE,
        )
        if m_bet:
            metric = m_bet.group("metric").strip()
            a = m_bet.group("a").strip()
            b = m_bet.group("b").strip()
            sub_queries = [f"What is {metric} for {a}?", f"What is {metric} for {b}?"]
            method = "between_and_entities"

    # Pattern 4: Compare <metric> of [plural noun] <ID1/Entity1> and <ID2/Entity2>
    if not sub_queries:
        m_of = re.match(
            r"^\s*(?:please\s+)?compare\s+(?:the\s+)?(?P<metric>.+?)\s+(?:of|for)\s+(?P<group_noun>employees?|contractors?|services?|products?)?\s*(?P<a>[A-Z0-9][A-Za-z0-9\-_]+(?:\s+[A-Z][a-z]+)?)\s+and\s+(?P<b>[A-Z0-9][A-Za-z0-9\-_]+(?:\s+[A-Z][a-z]+)?)[?.!]*$",
            q,
            re.IGNORECASE,
        )
        if m_of:
            metric = m_of.group("metric").strip()
            g_noun = (m_of.group("group_noun") or "").strip().rstrip("s")
            prefix = f"{g_noun} " if g_noun else ""
            sub_queries = [
                f"What is {metric} of {prefix}{m_of.group('a').strip()}?",
                f"What is {metric} of {prefix}{m_of.group('b').strip()}?",
            ]
            method = "compare_two_entities"

    # Pattern 5: Compare <A> against/vs/versus <B> [and <C>]
    if not sub_queries:
        m_vs = re.match(
            r"^\s*(?:please\s+)?(?:compare\s+(?:the\s+)?)?(?P<a>.+?)\s+(?:against|versus|vs\.?)\s+(?P<rest>.+?)[?.!]*$",
            q,
            re.IGNORECASE,
        )
        if m_vs:
            a_part = re.sub(r"^(?:the\s+|differences?\s+between\s+)", "", m_vs.group("a").strip(), flags=re.IGNORECASE)
            rest_parts = [p.strip() for p in re.split(r"\s+\band\b\s+", m_vs.group("rest").strip(), flags=re.IGNORECASE) if len(p.strip()) >= 4]
            cands = [f"What is {a_part}?"] + [f"What is {rp}?" for rp in rest_parts]
            if len(cands) >= 2:
                sub_queries = cands[:cap]
                method = "against_or_versus"

    # Pattern 6: "What are both <A> and <B> [<tail>]?"
    if not sub_queries:
        m_both = re.match(
            r"^\s*what\s+(?:is|are)\s+both\s+(?:the\s+)?(?P<a>.+?)\s+and\s+(?:the\s+)?(?P<b>.+?)[?.!]*$",
            q,
            re.IGNORECASE,
        )
        if m_both:
            a_p = m_both.group("a").strip()
            b_p = m_both.group("b").strip()
            # Carry shared trailing prepositional tail ("for full-time employees" / "per minute")
            m_tail = re.search(r"(\s+(?:for|of|in|per)\s+[^,?.!]+)$", b_p, re.IGNORECASE)
            if m_tail and not re.search(r"\b(?:for|of|in|per)\b", a_p, re.IGNORECASE):
                a_p = f"{a_p}{m_tail.group(1)}"
            sub_queries = [f"What is {a_p}?", f"What is {b_p}?"]
            method = "both_a_and_b"

    # Pattern 7: Generic "Compare <A> and <B>" fallback
    if not sub_queries:
        m_cmp = re.match(
            r"^\s*(?:please\s+)?(?:compare|difference\s+between)\s+(?P<a>.+?)\s+and\s+(?P<b>.+?)[?.!]*$",
            q,
            re.IGNORECASE,
        )
        if m_cmp:
            sub_queries = [
                f"What are the details of {m_cmp.group('a').strip()}?",
                f"What are the details of {m_cmp.group('b').strip()}?",
            ]
            method = "compare_and_split"

    # Deduplicate preserving order
    deduped: List[str] = []
    seen_low: Set[str] = set()
    for sq in sub_queries:
        clean_sq = re.sub(r"\s+", " ", sq).strip()
        if clean_sq and clean_sq.lower() not in seen_low:
            seen_low.add(clean_sq.lower())
            deduped.append(clean_sq)

    llm_calls_used = 0
    union_valid = _validate_union_coverage(q, deduped) if len(deduped) >= 2 else False

    if (len(deduped) < 2 or not union_valid) and allow_llm_fallback and llm_client is not None:
        try:
            prompt = (
                f"Split the following multi-part question into at most {cap} short standalone sub-questions "
                "(one per line, no numbering, preserve every ID/number/entity verbatim):\n"
                f"{q}"
            )
            llm_calls_used += 1
            raw = (llm_client.generate(prompt) or "").strip()
            llm_parts = [ln.strip("-*0123456789. ").strip() for ln in raw.splitlines() if len(ln.strip()) >= 5][:cap]
            if len(llm_parts) >= 2 and _validate_union_coverage(q, llm_parts):
                deduped = llm_parts
                method = "llm_decompose_fallback"
                union_valid = True
        except Exception as exc:
            logger.warning("Optional decompose LLM fallback failed (%s); keeping deterministic fallback.", exc)

    if len(deduped) < 2 or not union_valid:
        return {
            "sub_queries": [q],
            "decomposed": False,
            "method": "single_query_fallback" if deduped else "not_decomposable",
            "union_valid": True,
            "llm_calls_used": llm_calls_used,
            "skipped_reason": "rule_based_decomposer_fallback",
        }

    return {
        "sub_queries": deduped[:cap],
        "decomposed": True,
        "method": method,
        "union_valid": True,
        "llm_calls_used": llm_calls_used,
        "skipped_reason": "rule_based_decomposer" if llm_calls_used == 0 else None,
    }


def execute_multipart_retrieval(
    db: Session,
    question: str,
    source_ids: List[int],
    strategy: str = "hybrid_rerank",
    filters: Optional[RetrievalFilters] = None,
    top_k: int = 5,
    candidates_n: int = 30,
    min_score: Optional[float] = None,
    min_bm25: Optional[float] = None,
    min_rerank: Optional[float] = None,
    embedder: Optional[Any] = None,
    lexical_retriever: Optional[Any] = None,
    reranker: Optional[Any] = None,
    index_run_ids: Optional[List[int]] = None,
    scope: Optional[Any] = None,
    gate_config: Optional[Any] = None,
    reranker_model: Optional[str] = None,
    context_config: Optional[Any] = None,
    max_subqueries: int = 4,
    infra_config: Optional[Any] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, float], List[int], Dict[str, Any]]:
    """
    Execute per-sub-query hybrid/rerank retrieval, interleave & deduplicate results,
    and verify evidence coverage for each sub-query.

    Returns:
      (merged_chunks, overall_evidence, stage_latencies, resolved_run_ids, multipart_info)
    """
    t0 = time.perf_counter()
    decomp = decompose_question(question, max_subqueries=max_subqueries)
    sub_queries = decomp["sub_queries"]

    if not decomp["decomposed"] or len(sub_queries) <= 1:
        chunks, evidence, latencies, run_ids = execute_pipeline(
            db=db,
            question=question,
            source_ids=source_ids,
            strategy=strategy,
            filters=filters,
            top_k=top_k,
            candidates_n=candidates_n,
            min_score=min_score,
            min_bm25=min_bm25,
            min_rerank=min_rerank,
            embedder=embedder,
            lexical_retriever=lexical_retriever,
            reranker=reranker,
            index_run_ids=index_run_ids,
            scope=scope,
            gate_config=gate_config,
            reranker_model=reranker_model,
            context_config=context_config,
            infra_config=infra_config,
        )
        return chunks, evidence, latencies, run_ids, {
            "decomposed": False,
            "method": decomp["method"],
            "sub_queries": sub_queries,
            "coverage": [{"sub_query": question, "covered": bool(evidence.get("passed", False)), "decision": evidence.get("decision"), "chunk_ids": [c["chunk_id"] for c in chunks[:top_k]]}],
            "missing_parts": [] if evidence.get("passed", False) else [question],
            "all_parts_covered": bool(evidence.get("passed", False)),
            "decompose_llm_calls": int(decomp.get("llm_calls_used", 0)),
        }

    per_sub_chunks: List[List[Dict[str, Any]]] = []
    sub_coverage: List[Dict[str, Any]] = []
    missing_parts: List[str] = []
    agg_latencies: Dict[str, float] = {"filter": 0.0, "dense": 0.0, "lexical": 0.0, "fuse": 0.0, "rerank": 0.0}
    all_run_ids: List[int] = []
    evidences: List[Dict[str, Any]] = []

    sub_k = max(3, top_k)
    for sq in sub_queries:
        sq_chunks, sq_ev, sq_lat, sq_runs = execute_pipeline(
            db=db,
            question=sq,
            source_ids=source_ids,
            strategy=strategy,
            filters=filters,
            top_k=sub_k,
            candidates_n=candidates_n,
            min_score=min_score,
            min_bm25=min_bm25,
            min_rerank=min_rerank,
            embedder=embedder,
            lexical_retriever=lexical_retriever,
            reranker=reranker,
            index_run_ids=index_run_ids,
            scope=scope,
            gate_config=gate_config,
            reranker_model=reranker_model,
            context_config=context_config,
            infra_config=infra_config,
        )
        per_sub_chunks.append(sq_chunks)
        evidences.append(sq_ev)
        for k_lat in agg_latencies:
            agg_latencies[k_lat] = round(agg_latencies[k_lat] + float(sq_lat.get(k_lat, 0.0)), 2)
        for rid in sq_runs:
            if rid not in all_run_ids:
                all_run_ids.append(rid)

        sq_passed = bool(sq_ev.get("passed", False)) and len(sq_chunks) > 0
        sub_coverage.append({
            "sub_query": sq,
            "covered": sq_passed,
            "decision": sq_ev.get("decision") or ("pass" if sq_passed else "insufficient_evidence"),
            "top_score": sq_chunks[0]["score"] if sq_chunks else None,
            "chunk_ids": [c["chunk_id"] for c in sq_chunks[:sub_k]],
        })
        if not sq_passed:
            missing_parts.append(sq)

    # Round-robin merge with deduplication by chunk_id
    merged: List[Dict[str, Any]] = []
    seen_cids: Set[int] = set()
    max_len = max((len(lst) for lst in per_sub_chunks), default=0)
    for idx in range(max_len):
        for lst in per_sub_chunks:
            if idx >= len(lst):
                continue
            ch = lst[idx]
            cid = ch.get("chunk_id")
            if cid in seen_cids:
                continue
            seen_cids.add(cid)
            merged.append(dict(ch))

    # Assign merged ranks cleanly
    for new_rank, ch in enumerate(merged, start=1):
        ch["rank"] = new_rank

    any_passed = any(sc["covered"] for sc in sub_coverage)
    all_covered = len(missing_parts) == 0
    best_ev = max(evidences, key=lambda e: float((e.get("signals") or {}).get("top_rerank", e.get("top_score", 0.0))), default={})
    overall_decision = "pass" if all_covered else ("weak_evidence" if any_passed else "insufficient_evidence")
    overall_evidence = dict(best_ev)
    overall_evidence["passed"] = any_passed
    overall_evidence["decision"] = overall_decision
    overall_evidence["multipart_coverage"] = {
        "total_subqueries": len(sub_queries),
        "covered_count": len(sub_queries) - len(missing_parts),
        "missing_parts": missing_parts,
    }
    if not any_passed:
        overall_evidence["signal"] = "multipart_insufficient_evidence"

    multipart_info = {
        "decomposed": True,
        "method": decomp["method"],
        "sub_queries": sub_queries,
        "coverage": sub_coverage,
        "missing_parts": missing_parts,
        "all_parts_covered": all_covered,
        "decompose_llm_calls": int(decomp.get("llm_calls_used", 0)),
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
    return merged, overall_evidence, agg_latencies, all_run_ids, multipart_info
