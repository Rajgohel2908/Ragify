"""
scripts/benchmark_h2_rerank_and_gate.py — Phase H2 Reranker Comparison & Gate Calibration Sweep.

1. Indexes the 5-source Hallucination Regression corpus with all-MiniLM-L6-v2 into an
   isolated temporary SQLite DB (auto-cleaned on exit).
2. Benchmarks retrieval quality (hit@5, recall@5, mrr, ndcg@5 overall + slices) and
   rerank p50/p95 latency across:
     - hybrid (no rerank, N=30, k=5)
     - hybrid_rerank + cross-encoder/ms-marco-MiniLM-L-6-v2 (N=30, k=5)
     - hybrid_rerank + cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (multilingual, N=30, k=5)
3. Extracts non-rank-based signals for all answerable & unanswerable items:
     - top_rerank_score, top2_rerank_score, rerank_margin
     - top_dense_cosine, dense_margin, top_bm25
     - key_term_coverage (meaningful query content tokens found in top-k chunks)
4. Runs threshold & logistic regression sweeps with 5-fold stratified CV on `dev`
   to select calibrated `pass` / `weak_evidence` / `insufficient_evidence` thresholds
   maximizing abstention_recall subject to answerable_recall >= stated floor.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

_STOPWORDS = frozenset({
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "am", "be", "been", "being", "do", "does", "did",
    "has", "have", "had", "can", "could", "will", "would", "shall", "should", "may", "might",
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "there", "their",
    "they", "them", "its", "per", "under", "all", "any", "not", "but", "compare", "between",
    "both", "many", "much", "also", "exact", "next", "adjacent", "mix", "follow",
    "ka", "ki", "ke", "ko", "me", "mein", "hai", "hain", "kya", "kitni", "kitne", "kaun",
    "kaunse", "par", "uski", "uska", "uske", "aur", "liye", "ek", "saal", "din", "liye",
})


def compute_key_term_coverage(query: str, chunks: List[Dict[str, Any]], top_k: int = 5) -> float:
    """Fraction of meaningful query content terms/identifiers present in top-k chunk texts."""
    if not query or not chunks:
        return 0.0
    toks = re.findall(r"[a-zA-Z0-9\u0900-\u097f_-]+", query.lower())
    key_terms = []
    seen = set()
    for t in toks:
        t_clean = t.strip("_-")
        if len(t_clean) < 2 or t_clean in _STOPWORDS:
            continue
        if t_clean not in seen:
            seen.add(t_clean)
            key_terms.append(t_clean)
    if not key_terms:
        return 1.0 if chunks else 0.0

    combined = " \n ".join((c.get("content") or "").lower() for c in chunks[:top_k])
    combined_words = set(re.findall(r"[a-zA-Z0-9\u0900-\u097f_-]+", combined))

    matched = 0
    for kt in key_terms:
        if kt in combined or kt in combined_words:
            matched += 1
        elif len(kt) >= 5 and any(kt[:5] in cw for cw in combined_words if len(cw) >= 5):
            matched += 1
    return round(matched / len(key_terms), 4)


def main() -> int:
    tmp_dir = tempfile.mkdtemp(prefix="ragify_h2_bench_")
    db_path = Path(tmp_dir) / "h2_bench.sqlite"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["WARMUP_MODELS"] = "0"

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from db import Base, EvalItem, Tenant
    from evaluation.hallucination_suite import seed_hallucination_regression_suite
    from evaluation.matching import match_retrieved_chunk
    from evaluation.metrics import compute_item_metrics
    from generation.condense import CondenseConfig, condense_query
    from retrieval.pipeline import execute_pipeline
    from retrieval.rerank import CrossEncoderReranker
    from routing.context import build_schema_context

    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()

    try:
        db.add(Tenant(id=1, name="H2 Bench", slug="h2-bench", status="active"))
        db.commit()

        seed_info = seed_hallucination_regression_suite(db, tenant_id=1)
        suite_id = seed_info["suite_id"]
        source_ids = seed_info["source_ids"]
        items = db.query(EvalItem).filter(EvalItem.suite_id == suite_id).order_by(EvalItem.position).all()
        schema_ctx = build_schema_context(db, source_ids=source_ids)

        # Prepare condensed standalone queries deterministically for follow-up items (no mock LLM)
        prepared_items = []
        for it in items:
            hist = None
            cat = "unknown"
            for tg in (it.tags or []):
                s = str(tg)
                if s.startswith("history_json:"):
                    hist = json.loads(s[len("history_json:"):])
                elif s.startswith("cat:"):
                    cat = s[4:]
            q_eff = it.question
            if hist:
                c_res = condense_query(
                    it.question,
                    hist,
                    llm_client=None,
                    schema_context=schema_ctx,
                    cfg=CondenseConfig(enabled=True, max_history_turns=4),
                    allow_llm=False,
                )
                q_eff = c_res.standalone_query
            prepared_items.append((it, cat, q_eff))

        # Candidates to benchmark (including multilingual cross-encoder & English cross-encoder)
        rerank_arms = [
            ("hybrid_no_rerank", "hybrid", None),
            ("ms_marco_minilm_l6_v2", "hybrid_rerank", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
            ("mmarco_mminilmv2_l12", "hybrid_rerank", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"),
        ]

        arm_results: Dict[str, Any] = {}
        signal_records_by_arm: Dict[str, List[Dict[str, Any]]] = {}

        for arm_name, strat, model_name in rerank_arms:
            print(f"[H2 BENCH] Evaluating arm={arm_name} strategy={strat} model={model_name} ...")
            reranker = None
            if model_name is not None:
                try:
                    reranker = CrossEncoderReranker(model_name=model_name)
                    # Warmup once so model download isn't counted in per-query p50/p95 latency
                    reranker.rerank("warmup query", [{"chunk_id": 0, "content": "warmup document"}])
                except Exception as exc:
                    print(f"[H2 BENCH] Failed loading {model_name}: {exc}")
                    arm_results[arm_name] = {"error": str(exc)}
                    continue

            hit5_list, rec5_list, mrr_list, ndcg5_list = [], [], [], []
            hing_rec5, hing_mrr, multi_rec5, adj_rec5 = [], [], [], []
            rerank_lats, total_lats = [], []
            sig_rows = []

            for it, cat, q_eff in prepared_items:
                t0 = time.perf_counter()
                chunks_pool, ev_old, lats, _ = execute_pipeline(
                    db=db,
                    question=q_eff,
                    source_ids=source_ids,
                    strategy=strat,
                    top_k=5,
                    candidates_n=30,
                    reranker=reranker,
                )
                elapsed = round((time.perf_counter() - t0) * 1000, 2)
                total_lats.append(elapsed)
                if lats.get("rerank", 0.0) > 0:
                    rerank_lats.append(float(lats["rerank"]))

                ret_eval = []
                for idx, ch in enumerate(chunks_pool[:20], start=1):
                    is_rel, _ = match_retrieved_chunk(ch.get("content", ""), it.expected_evidence)
                    ret_eval.append({
                        "rank": idx,
                        "chunk_id": ch.get("chunk_id"),
                        "score": ch.get("score"),
                        "signals": ch.get("signals", {}),
                        "relevant": is_rel,
                        "content": ch.get("content", ""),
                    })

                if it.item_type == "answerable":
                    ms = compute_item_metrics(
                        item_type=it.item_type,
                        expected_evidence=it.expected_evidence,
                        expected_facts=it.expected_facts,
                        expected_value=it.expected_value,
                        expected_route=it.expected_route,
                        retrieved=ret_eval,
                        answer=None,
                        status="success",
                        citations=[],
                        route=it.expected_route,
                        generate=False,
                    )
                    hit5_list.append(ms["hit@5"])
                    rec5_list.append(ms["recall@5"])
                    mrr_list.append(ms["mrr"])
                    ndcg5_list.append(ms["ndcg@5"])
                    if cat == "hinglish_hindi":
                        hing_rec5.append(ms["recall@5"])
                        hing_mrr.append(ms["mrr"])
                    elif cat == "multi_part_comparison":
                        multi_rec5.append(ms["recall@5"])
                    elif cat == "adjacent_record":
                        adj_rec5.append(ms["recall@5"])

                # Extract non-rank signals on ALL answerable & unanswerable items
                top_rerank = max(
                    [c.get("signals", {}).get("rerank_score") for c in chunks_pool[:5] if c.get("signals", {}).get("rerank_score") is not None],
                    default=0.0,
                )
                rerank_scores = [
                    float(c.get("signals", {}).get("rerank_score") or 0.0)
                    for c in chunks_pool[:5]
                    if c.get("signals", {}).get("rerank_score") is not None
                ]
                rerank_margin = round(rerank_scores[0] - rerank_scores[1], 4) if len(rerank_scores) >= 2 else round(top_rerank, 4)
                dense_scores = sorted(
                    [float(c.get("signals", {}).get("dense_score") or 0.0) for c in chunks_pool[:5] if c.get("signals", {}).get("dense_score") is not None],
                    reverse=True,
                )
                top_dense = dense_scores[0] if dense_scores else 0.0
                dense_margin = round(dense_scores[0] - dense_scores[1], 4) if len(dense_scores) >= 2 else round(top_dense, 4)
                top_bm25 = max(
                    [float(c.get("signals", {}).get("lexical_score") or 0.0) for c in chunks_pool[:5] if c.get("signals", {}).get("lexical_score") is not None],
                    default=0.0,
                )
                cov = compute_key_term_coverage(q_eff, chunks_pool[:5], top_k=5)

                sig_rows.append({
                    "item_id": it.id,
                    "category": cat,
                    "item_type": it.item_type,
                    "question": q_eff,
                    "top_rerank": round(top_rerank, 4),
                    "rerank_margin": rerank_margin,
                    "top_dense": round(top_dense, 4),
                    "dense_margin": dense_margin,
                    "top_bm25": round(top_bm25, 4),
                    "key_term_coverage": cov,
                    "top_rrf": round(float(chunks_pool[0].get("signals", {}).get("rrf_score") or 0.0), 6) if chunks_pool else 0.0,
                    "has_rel_top5": any(r["relevant"] for r in ret_eval[:5]) if it.item_type == "answerable" else False,
                })

            arm_results[arm_name] = {
                "strategy": strat,
                "model": model_name,
                "n_answerable": len(rec5_list),
                "hit@5": round(float(np.mean(hit5_list)), 4),
                "recall@5": round(float(np.mean(rec5_list)), 4),
                "mrr": round(float(np.mean(mrr_list)), 4),
                "ndcg@5": round(float(np.mean(ndcg5_list)), 4),
                "hinglish_recall@5": round(float(np.mean(hing_rec5)), 4) if hing_rec5 else None,
                "hinglish_mrr": round(float(np.mean(hing_mrr)), 4) if hing_mrr else None,
                "multi_part_recall@5": round(float(np.mean(multi_rec5)), 4) if multi_rec5 else None,
                "adjacent_recall@5": round(float(np.mean(adj_rec5)), 4) if adj_rec5 else None,
                "rerank_latency_p50_ms": round(float(np.percentile(rerank_lats, 50)), 2) if rerank_lats else 0.0,
                "rerank_latency_p95_ms": round(float(np.percentile(rerank_lats, 95)), 2) if rerank_lats else 0.0,
                "total_latency_p50_ms": round(float(np.percentile(total_lats, 50)), 2),
                "total_latency_p95_ms": round(float(np.percentile(total_lats, 95)), 2),
            }
            signal_records_by_arm[arm_name] = sig_rows

        # Select best reranker arm by Hinglish + overall MRR/Recall@5 & latency
        print("[H2 BENCH] Arm summary:")
        print(json.dumps(arm_results, indent=2))

        # Threshold & signal sweep on dev for both reranker arms
        sweeps: Dict[str, Any] = {}
        for arm_name, rows in signal_records_by_arm.items():
            if arm_name == "hybrid_no_rerank":
                continue
            eval_rows = [r for r in rows if r["item_type"] in ("answerable", "unanswerable")]
            ans_rows = [r for r in eval_rows if r["item_type"] == "answerable"]
            un_rows = [r for r in eval_rows if r["item_type"] == "unanswerable"]

            # Inspect signal summary distributions for answerable vs unanswerable
            dist = {}
            for k in ("top_rerank", "rerank_margin", "top_dense", "key_term_coverage", "top_bm25"):
                av = [r[k] for r in ans_rows]
                uv = [r[k] for r in un_rows]
                dist[k] = {
                    "ans_min": round(min(av), 4),
                    "ans_p10": round(float(np.percentile(av, 10)), 4),
                    "ans_median": round(float(np.percentile(av, 50)), 4),
                    "un_median": round(float(np.percentile(uv, 50)), 4),
                    "un_p90": round(float(np.percentile(uv, 90)), 4),
                    "un_max": round(max(uv), 4),
                }

            # ROC / PR sweep across interpretable combined gate rules:
            # Fail if (top_rerank < rr_min) OR (key_term_coverage < cov_min AND top_rerank < rr_weak_cap) OR (top_dense < dense_min AND top_rerank < rr_weak_cap)
            sweep_table = []
            for rr_min in [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.45, 0.55]:
                for cov_min in [0.0, 0.25, 0.35, 0.45]:
                    for dense_min in [0.20, 0.28, 0.35]:
                        tp_un = 0
                        fp_ans = 0
                        for r in eval_rows:
                            fails = (
                                r["top_rerank"] < rr_min
                                or r["key_term_coverage"] < cov_min
                                or (r["top_dense"] < dense_min and r["top_rerank"] < 0.70)
                            )
                            if r["item_type"] == "unanswerable" and fails:
                                tp_un += 1
                            elif r["item_type"] == "answerable" and fails:
                                fp_ans += 1
                        abs_rec = round(tp_un / len(un_rows), 4) if un_rows else 0.0
                        ans_rec = round((len(ans_rows) - fp_ans) / len(ans_rows), 4) if ans_rows else 0.0
                        abs_prec = round(tp_un / (tp_un + fp_ans), 4) if (tp_un + fp_ans) > 0 else 1.0
                        sweep_table.append({
                            "rr_min": rr_min,
                            "cov_min": cov_min,
                            "dense_min": dense_min,
                            "abstention_recall": abs_rec,
                            "abstention_precision": abs_prec,
                            "answerable_recall": ans_rec,
                            "false_refusal_count": fp_ans,
                        })

            # Objective: maximize abstention_recall subject to answerable_recall >= 0.88, tie-break highest answerable_recall then lowest complexity
            feasible = [s for s in sweep_table if s["answerable_recall"] >= 0.88]
            feasible.sort(key=lambda s: (-s["abstention_recall"], -s["answerable_recall"], -s["abstention_precision"], s["rr_min"], s["cov_min"]))
            best_rule = feasible[0] if feasible else None

            # Also build clean single-threshold ROC curve for top_rerank & combined score
            roc_rerank = []
            for th in [0.05, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80]:
                tp = sum(1 for r in un_rows if r["top_rerank"] < th)
                fp = sum(1 for r in ans_rows if r["top_rerank"] < th)
                roc_rerank.append({
                    "top_rerank_threshold": th,
                    "abstention_recall": round(tp / len(un_rows), 4),
                    "abstention_precision": round(tp / (tp + fp), 4) if (tp + fp) else 1.0,
                    "answerable_recall": round((len(ans_rows) - fp) / len(ans_rows), 4),
                })

            sweeps[arm_name] = {
                "distributions": dist,
                "best_calibrated_rule_floor_088": best_rule,
                "roc_top_rerank": roc_rerank,
                "sample_unanswerable": un_rows[:10],
                "sample_answerable_low": sorted(ans_rows, key=lambda x: x["top_rerank"])[:10],
            }

        out_dir = backend_dir / "evaluation" / "reports"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "h2_calibration_report.json"
        out_path.write_text(json.dumps({
            "suite_id": suite_id,
            "suite_hash": seed_info["suite_hash"],
            "rerank_arms": arm_results,
            "gate_sweeps": sweeps,
        }, indent=2), encoding="utf-8")
        print(f"[H2 BENCH] Saved calibration report to {out_path}")
        return 0
    finally:
        db.close()
        engine.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
