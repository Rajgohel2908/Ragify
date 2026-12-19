"""
retrieval/pipeline.py — Multi-strategy retrieval pipeline with metadata filtering,
evidence gates, explainability signals, and latency tracking.

Strategies supported:
1. 'dense'        — Baseline pgvector HNSW cosine similarity.
2. 'lexical'      — BM25 lexical retriever with LRU caching.
3. 'hybrid'       — Dense top N + BM25 top N fused via Reciprocal Rank Fusion (RRF).
4. 'hybrid_rerank'— Hybrid top RERANK_TOP_N reranked via CrossEncoder.

Every candidate carries:
signals = {
    "dense_rank": int | None,
    "dense_score": float | None,
    "lexical_rank": int | None,
    "lexical_score": float | None,
    "rrf_score": float | None,
    "rerank_score": float | None,
    "final_rank": int,
    "matched_terms": List[str],
}
"""

import logging
import re
import time
from typing import List, Dict, Any, Optional, Set, Tuple
from sqlalchemy.orm import Session

import config
from indexing.embedder import Embedder, get_embedder
from retrieval.dense import retrieve_dense, resolve_index_run_ids
from retrieval.lexical import LexicalRetriever, get_lexical_retriever
from retrieval.rerank import Reranker, get_reranker
from retrieval.gate import GATE_STOPWORDS, GateConfig, evaluate_calibrated_gate
from retrieval.infra import InfraConfig, resolve_infra_config
from retrieval.fusion import reciprocal_rank_fusion
from retrieval.filters import RetrievalFilters, resolve_allowed_chunk_ids

logger = logging.getLogger(__name__)


def evaluate_evidence_gate(
    strategy: str,
    candidates: List[Dict[str, Any]],
    min_score: float,
    min_bm25: float,
    min_rerank: float,
    *,
    question: Optional[str] = None,
    gate_config: Optional[GateConfig] = None,
    min_score_explicit: Optional[float] = None,
    min_bm25_explicit: Optional[float] = None,
    min_rerank_explicit: Optional[float] = None,
    searched_sources: Optional[List[str]] = None,
    context_config: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Evaluate explicit, per-strategy evidence gate:
    - When gate_config has mode='calibrated': non-rank calibrated 3-tier gate (`pass` | `weak_evidence` | `insufficient_evidence`).
    - When gate_config is None or mode='legacy': legacy single-threshold per strategy.
    """
    if gate_config is not None and gate_config.mode == "calibrated":
        return evaluate_calibrated_gate(
            strategy=strategy,
            candidates=candidates,
            question=question,
            cfg=gate_config,
            min_score_override=min_score_explicit,
            min_bm25_override=min_bm25_explicit,
            min_rerank_override=min_rerank_explicit,
            searched_sources=searched_sources,
            context_config=context_config,
        )

    if not candidates:
        return {
            "passed": False,
            "decision": "insufficient_evidence",
            "strategy": strategy,
            "signal": "none",
            "values": {},
            "thresholds": {
                "min_score": min_score,
                "min_bm25": min_bm25,
                "min_rerank": min_rerank,
            },
        }

    if strategy == "dense":
        best_cosine = max([c["score"] for c in candidates], default=0.0)
        passed = bool(best_cosine >= min_score)
        return {
            "passed": passed,
            "decision": "pass" if passed else "insufficient_evidence",
            "strategy": strategy,
            "signal": "cosine" if passed else "none",
            "values": {"cosine": best_cosine},
            "thresholds": {"min_score": min_score},
        }

    elif strategy == "lexical":
        best_bm25 = max([c["score"] for c in candidates], default=0.0)
        passed = bool(best_bm25 >= min_bm25)
        return {
            "passed": passed,
            "decision": "pass" if passed else "insufficient_evidence",
            "strategy": strategy,
            "signal": "bm25" if passed else "none",
            "values": {"bm25": best_bm25},
            "thresholds": {"min_bm25": min_bm25},
        }

    elif strategy == "hybrid":
        dense_scores = [
            c["signals"]["dense_score"]
            for c in candidates
            if c.get("signals", {}).get("dense_score") is not None
        ]
        lexical_scores = [
            c["signals"]["lexical_score"]
            for c in candidates
            if c.get("signals", {}).get("lexical_score") is not None
        ]

        best_dense = max(dense_scores, default=0.0)
        best_bm25 = max(lexical_scores, default=0.0)
        has_exact_lexical_match = any(
            bool(c.get("signals", {}).get("matched_terms")) for c in candidates
        )

        dense_passed = bool(best_dense >= min_score)
        bm25_passed = bool(best_bm25 >= min_bm25)
        # Guardrail for short definitional queries (e.g. "what is inheritance") where
        # common topic words have lower BM25 IDF and MiniLM cosine sits at ~0.24-0.29.
        exact_guard_passed = bool(
            min_score <= 0.40
            and has_exact_lexical_match
            and (best_dense >= 0.22 or best_bm25 >= 0.25)
        )
        passed = bool(dense_passed or bm25_passed or exact_guard_passed)

        if dense_passed and bm25_passed:
            sig = "dense_and_bm25"
        elif dense_passed:
            sig = "dense"
        elif bm25_passed:
            sig = "bm25"
        elif exact_guard_passed:
            sig = "exact_term_and_dense"
        else:
            sig = "none"

        return {
            "passed": passed,
            "decision": "pass" if passed else "insufficient_evidence",
            "strategy": strategy,
            "signal": sig,
            "values": {"dense_cosine": best_dense, "bm25": best_bm25},
            "thresholds": {"min_score": min_score, "min_bm25": min_bm25},
        }

    elif strategy == "hybrid_rerank":
        rerank_scores = [
            c.get("signals", {}).get("rerank_score", c.get("score", 0.0))
            for c in candidates
        ]
        best_rerank = max(rerank_scores, default=0.0)
        passed = bool(best_rerank >= min_rerank)
        return {
            "passed": passed,
            "decision": "pass" if passed else "insufficient_evidence",
            "strategy": strategy,
            "signal": "rerank" if passed else "none",
            "values": {"rerank": best_rerank},
            "thresholds": {"min_rerank": min_rerank},
        }

    else:
        raise ValueError(f"Unknown retrieval strategy: {strategy}")


_DOC_SUMMARY_RE = re.compile(
    r"\b(?:summarize|summarise|summary|overview|takeaways?|key\s+points?|topics?|written|gist)\b",
    re.IGNORECASE,
)


def _is_pure_doc_summary_query(question: Optional[str]) -> bool:
    q = (question or "").strip()
    if not q or not _DOC_SUMMARY_RE.search(q):
        return False
    toks = re.findall(r"[a-zA-Z0-9\u0900-\u097f_-]+", q.lower())
    meaningful = [t.strip("_-") for t in toks if len(t.strip("_-")) >= 2]
    return bool(meaningful) and all(t in GATE_STOPWORDS for t in meaningful)


def execute_pipeline(
    db: Session,
    question: str,
    source_ids: List[int],
    index_run_id: Optional[int] = None,
    strategy: str = "dense",
    filters: Optional[RetrievalFilters] = None,
    top_k: Optional[int] = None,
    candidates_n: Optional[int] = None,
    min_score: Optional[float] = None,
    min_bm25: Optional[float] = None,
    min_rerank: Optional[float] = None,
    embedder: Optional[Embedder] = None,
    lexical_retriever: Optional[LexicalRetriever] = None,
    reranker: Optional[Reranker] = None,
    index_run_ids: Optional[List[int]] = None,
    scope: Optional[Any] = None,
    gate_config: Optional[GateConfig] = None,
    reranker_model: Optional[str] = None,
    context_config: Optional[Any] = None,
    infra_config: Optional[InfraConfig] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, float], List[int]]:
    """
    Execute end-to-end multi-strategy retrieval pipeline.

    Returns:
        (retrieved_chunks, evidence_gate, latency_ms, resolved_run_ids)
    """
    eff_infra = infra_config or resolve_infra_config()
    valid_strategies = ("dense", "lexical", "hybrid", "hybrid_rerank")
    if strategy not in valid_strategies:
        raise ValueError(f"Invalid strategy '{strategy}'. Must be one of {valid_strategies}.")

    k = top_k if top_k is not None else config.TOP_K
    n = candidates_n if candidates_n is not None else (gate_config.candidates_n if gate_config else config.CANDIDATES_N)
    th_score = min_score if min_score is not None else config.MIN_SCORE
    th_bm25 = min_bm25 if min_bm25 is not None else config.MIN_BM25
    th_rerank = min_rerank if min_rerank is not None else config.MIN_RERANK
    active_reranker_model = reranker_model or (gate_config.reranker_model if gate_config else None)

    searched_source_names: List[str] = []
    if db is not None and source_ids:
        try:
            from db import Source
            s_rows = db.query(Source.name).filter(Source.id.in_(source_ids)).all()
            searched_source_names = [str(r[0]) for r in s_rows if r and r[0]]
        except Exception:
            searched_source_names = []

    t_pipeline_start = time.perf_counter()
    latency_ms = {
        "filter": 0.0,
        "dense": 0.0,
        "lexical": 0.0,
        "fuse": 0.0,
        "rerank": 0.0,
    }

    # Scope binding to prevent cross-space or cross-tenant leakage
    if scope is not None:
        allowed_sources = scope.resolve_allowed_source_ids(db)
        if source_ids:
            source_ids = [s for s in source_ids if s in allowed_sources]
        else:
            source_ids = list(allowed_sources)
        if not source_ids:
            evidence = {
                "passed": False,
                "strategy": strategy,
                "signal": "none",
                "values": {},
                "thresholds": {"min_score": th_score, "min_bm25": th_bm25, "min_rerank": th_rerank},
            }
            return [], evidence, latency_ms, []

    # 1. Resolve index runs
    from db import IndexRun
    if index_run_ids is not None:
        run_ids = [rid for rid in index_run_ids if db.query(IndexRun).filter(IndexRun.id == rid).first()]
    else:
        run_ids = resolve_index_run_ids(
            db,
            source_ids=source_ids,
            index_run_id=index_run_id,
            embed_model=eff_infra.embed_model,
        )
    if not run_ids:
        evidence = {
            "passed": False,
            "strategy": strategy,
            "signal": "none",
            "values": {},
            "thresholds": {"min_score": th_score, "min_bm25": th_bm25, "min_rerank": th_rerank},
        }
        return [], evidence, latency_ms, []

    # Normalize minor alphabetic typos against KB vocab before dense/lexical retrieval
    retrieval_question = question
    try:
        from retrieval.lexical import correct_query_typos_for_retrieval
        retrieval_question = correct_query_typos_for_retrieval(
            db, question, run_ids, lexical_retriever=lexical_retriever
        )
    except Exception:
        retrieval_question = question

    # 2. Stage 1: Metadata Filtering
    t0 = time.perf_counter()
    allowed_chunk_ids = resolve_allowed_chunk_ids(db, run_ids=run_ids, filters=filters)
    latency_ms["filter"] = max(round((time.perf_counter() - t0) * 1000, 2), 0.01)

    # Fast-fail if filters active but 0 chunks matched
    if allowed_chunk_ids is not None and len(allowed_chunk_ids) == 0:
        evidence = {
            "passed": False,
            "strategy": strategy,
            "signal": "none",
            "reason": "no_chunks_match_filters",
            "values": {},
            "thresholds": {"min_score": th_score, "min_bm25": th_bm25, "min_rerank": th_rerank},
        }
        return [], evidence, latency_ms, run_ids

    candidates: List[Dict[str, Any]] = []

    # 3. Strategy Execution
    if strategy == "dense":
        t0 = time.perf_counter()
        dense_results, _, _ = retrieve_dense(
            db=db,
            question=retrieval_question,
            source_ids=source_ids,
            index_run_id=index_run_id,
            top_k=k,
            embedder=embedder,
            allowed_chunk_ids=allowed_chunk_ids,
            index_run_ids=run_ids,
            infra_config=eff_infra,
        )
        latency_ms["dense"] = round((time.perf_counter() - t0) * 1000, 2)

        for c in dense_results:
            item = dict(c)
            signals = {
                "dense_rank": item["rank"],
                "dense_score": item["score"],
                "lexical_rank": None,
                "lexical_score": None,
                "rrf_score": None,
                "rerank_score": None,
                "final_rank": item["rank"],
                "matched_terms": [],
            }
            item["signals"] = signals
            candidates.append(item)

    elif strategy == "lexical":
        t0 = time.perf_counter()
        retriever = lexical_retriever or get_lexical_retriever(backend=eff_infra.lexical_backend)
        lex_results = retriever.retrieve(
            db=db,
            question=retrieval_question,
            run_ids=run_ids,
            top_k=n,
            allowed_chunk_ids=allowed_chunk_ids,
        )
        latency_ms["lexical"] = round((time.perf_counter() - t0) * 1000, 2)

        for rank, c in enumerate(lex_results[:k], start=1):
            item = dict(c)
            item["rank"] = rank
            signals = {
                "dense_rank": None,
                "dense_score": None,
                "lexical_rank": c["rank"],
                "lexical_score": c["score"],
                "rrf_score": None,
                "rerank_score": None,
                "final_rank": rank,
                "matched_terms": c.get("matched_terms", []),
            }
            item["signals"] = signals
            candidates.append(item)

    elif strategy in ("hybrid", "hybrid_rerank"):
        # Dense top N
        t0 = time.perf_counter()
        dense_results, _, _ = retrieve_dense(
            db=db,
            question=retrieval_question,
            source_ids=source_ids,
            index_run_id=index_run_id,
            top_k=n,
            embedder=embedder,
            allowed_chunk_ids=allowed_chunk_ids,
            index_run_ids=run_ids,
            infra_config=eff_infra,
        )
        latency_ms["dense"] = max(round((time.perf_counter() - t0) * 1000, 2), 0.01)

        # Lexical top N
        t0 = time.perf_counter()
        retriever = lexical_retriever or get_lexical_retriever(backend=eff_infra.lexical_backend)
        lex_results = retriever.retrieve(
            db=db,
            question=retrieval_question,
            run_ids=run_ids,
            top_k=n,
            allowed_chunk_ids=allowed_chunk_ids,
        )
        latency_ms["lexical"] = max(round((time.perf_counter() - t0) * 1000, 2), 0.01)

        dense_map = {c["chunk_id"]: c for c in dense_results}
        lex_map = {c["chunk_id"]: c for c in lex_results}

        # Reciprocal Rank Fusion
        t0 = time.perf_counter()
        fused = reciprocal_rank_fusion([dense_results, lex_results], k=config.RRF_K)
        latency_ms["fuse"] = max(round((time.perf_counter() - t0) * 1000, 2), 0.01)

        if strategy == "hybrid":
            for rank, item in enumerate(fused[:k], start=1):
                cid = item["chunk_id"]
                dense_item = dense_map.get(cid)
                lex_item = lex_map.get(cid)
                signals = {
                    "dense_rank": dense_item["rank"] if dense_item else None,
                    "dense_score": dense_item["score"] if dense_item else None,
                    "lexical_rank": lex_item["rank"] if lex_item else None,
                    "lexical_score": lex_item["score"] if lex_item else None,
                    "rrf_score": item["rrf_score"],
                    "rerank_score": None,
                    "final_rank": rank,
                    "matched_terms": lex_item.get("matched_terms", []) if lex_item else [],
                }
                candidate = dict(item)
                candidate["score"] = item["rrf_score"]
                candidate["rank"] = rank
                candidate["signals"] = signals
                candidates.append(candidate)

        else:  # hybrid_rerank
            rerank_engine = reranker or get_reranker(model_name=active_reranker_model)
            if not getattr(rerank_engine, "is_neural_reranker", True):
                # PassThroughReranker has no neural cross-encoder; fall back cleanly to RRF hybrid
                strategy = "hybrid"
                for rank, item in enumerate(fused[:k], start=1):
                    cid = item["chunk_id"]
                    dense_item = dense_map.get(cid)
                    lex_item = lex_map.get(cid)
                    signals = {
                        "dense_rank": dense_item["rank"] if dense_item else None,
                        "dense_score": dense_item["score"] if dense_item else None,
                        "lexical_rank": lex_item["rank"] if lex_item else None,
                        "lexical_score": lex_item["score"] if lex_item else None,
                        "rrf_score": item["rrf_score"],
                        "rerank_score": None,
                        "final_rank": rank,
                        "matched_terms": lex_item.get("matched_terms", []) if lex_item else [],
                    }
                    candidate = dict(item)
                    candidate["score"] = item["rrf_score"]
                    candidate["rank"] = rank
                    candidate["signals"] = signals
                    candidates.append(candidate)
            else:
                top_candidates_for_rerank = fused[:max(n, config.RERANK_TOP_N)]

                t0 = time.perf_counter()
                reranked = rerank_engine.rerank(query=retrieval_question, chunks=top_candidates_for_rerank)
                latency_ms["rerank"] = max(round((time.perf_counter() - t0) * 1000, 2), 0.01)

                for rank, item in enumerate(reranked[:k], start=1):
                    cid = item["chunk_id"]
                    dense_item = dense_map.get(cid)
                    lex_item = lex_map.get(cid)
                    signals = {
                        "dense_rank": dense_item["rank"] if dense_item else None,
                        "dense_score": dense_item["score"] if dense_item else None,
                        "lexical_rank": lex_item["rank"] if lex_item else None,
                        "lexical_score": lex_item["score"] if lex_item else None,
                        "rrf_score": item.get("rrf_score"),
                        "rerank_score": item.get("rerank_score"),
                        "final_rank": rank,
                        "matched_terms": lex_item.get("matched_terms", []) if lex_item else [],
                    }
                    candidate = dict(item)
                    candidate["score"] = item.get("rerank_score", item.get("score", 0.0))
                    candidate["rank"] = rank
                    candidate["signals"] = signals
                    candidates.append(candidate)

    # 4. Evidence Gate Evaluation
    evidence = evaluate_evidence_gate(
        strategy=strategy,
        candidates=candidates,
        min_score=th_score,
        min_bm25=th_bm25,
        min_rerank=th_rerank,
        question=question,
        gate_config=gate_config,
        min_score_explicit=min_score,
        min_bm25_explicit=min_bm25,
        min_rerank_explicit=min_rerank,
        searched_sources=searched_source_names,
        context_config=context_config,
    )

    if (not evidence.get("passed")) and db is not None and run_ids and _is_pure_doc_summary_query(question):
        try:
            from db import Chunk, Source
            from indexing.injection_detector import is_chunk_quarantined

            q_rep = db.query(Chunk).filter(
                Chunk.index_run_id.in_(run_ids),
                Chunk.record_id.is_(None),
            )
            if allowed_chunk_ids is not None:
                q_rep = q_rep.filter(Chunk.id.in_(list(allowed_chunk_ids)))
            all_rows = [
                r for r in q_rep.order_by(Chunk.source_id.asc(), Chunk.chunk_index.asc()).all()
                if not is_chunk_quarantined(r) and (r.content or "").strip()
            ]
            if all_rows:
                target_n = min(max(1, k), len(all_rows))
                if target_n == len(all_rows):
                    picked = all_rows
                else:
                    step = (len(all_rows) - 1) / max(1, target_n - 1)
                    idxs = sorted({round(i * step) for i in range(target_n)})
                    picked = [all_rows[i] for i in idxs]
                src_names = {
                    s.id: s.name
                    for s in db.query(Source).filter(Source.id.in_({r.source_id for r in picked})).all()
                }
                rep_candidates: List[Dict[str, Any]] = []
                for rank_i, row in enumerate(picked, start=1):
                    meta = dict(row.metadata_) if isinstance(row.metadata_, dict) else {}
                    if "source_name" not in meta and row.source_id in src_names:
                        meta["source_name"] = src_names[row.source_id]
                    rep_candidates.append({
                        "chunk_id": row.id,
                        "source_id": row.source_id,
                        "document_id": row.document_id,
                        "record_id": row.record_id,
                        "index_run_id": row.index_run_id,
                        "chunk_index": row.chunk_index,
                        "source_version": getattr(row, "source_version", 1),
                        "section_id": getattr(row, "section_id", None),
                        "heading_path": getattr(row, "heading_path", None),
                        "origin": getattr(row, "origin", None) or meta.get("origin") or "native_text",
                        "origin_confidence": getattr(row, "origin_confidence", None),
                        "chunker_version": getattr(row, "chunker_version", None),
                        "content": row.content,
                        "metadata": meta,
                        "score": 0.5,
                        "rank": rank_i,
                        "signals": {
                            "dense_score": 0.5,
                            "lexical_score": None,
                            "rrf_score": None,
                            "rerank_score": None,
                            "final_rank": rank_i,
                            "matched_terms": [],
                            "representative_doc_summary": True,
                        },
                    })
                candidates = rep_candidates
                evidence["passed"] = True
                evidence["decision"] = "pass"
                evidence["signal"] = "document_summary_representative_chunks"
                evidence["message"] = None
                evidence["missing_terms"] = []
        except Exception as exc:
            logger.debug("Representative doc summary sampling skipped: %s", exc)

    return candidates, evidence, latency_ms, run_ids
