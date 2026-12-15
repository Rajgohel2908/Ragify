"""
scripts/run_hallucination_baseline.py — Phase H0 Hallucination Baseline Runner.

Creates an isolated evaluation database (separate from production and demo databases),
indexes the 5-source Hallucination Regression corpus with the production embedder,
validates label lint, executes the H0 baseline EvalRun(s), captures real redacted
QueryTrace samples from execute_query(), and writes the saved baseline report under
backend/evaluation/reports/.

Usage:
  venv/Scripts/python.exe backend/scripts/run_hallucination_baseline.py --live --budget 120
  venv/Scripts/python.exe backend/scripts/run_hallucination_baseline.py            # retrieval baseline + sample live traces
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Ragify Hallucination Benchmark Runner")
    parser.add_argument("--live", action="store_true", help="Run live Gemini generation over the full regression suite")
    parser.add_argument("--phase", type=str, default="h0", choices=["h0", "h1_ab", "h2_ab", "h3_ab", "h4_ab"], help="Which phase benchmark to execute")
    parser.add_argument("--budget", type=int, default=150, help="Max LLM calls for live run")
    parser.add_argument(
        "--out-dir",
        type=str,
        default=str(backend_dir / "evaluation" / "reports"),
        help="Output directory for baseline artifacts",
    )
    args = parser.parse_args()

    tmp_dir = tempfile.mkdtemp(prefix="ragify_h0_baseline_")
    db_path = Path(tmp_dir) / "h0_baseline.sqlite"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["WARMUP_MODELS"] = "0"

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import hashlib
    from db import Base, EvalRun, QueryTrace, Tenant
    from evaluation.judge import CallBudgetTracker
    from evaluation.engine import (
        execute_eval_run,
        generate_markdown_scorecard,
        generate_run_report,
    )

    def _cfg_hash(var: dict) -> str:
        return hashlib.sha256(json.dumps(var, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    from evaluation.hallucination_suite import seed_hallucination_regression_suite
    from generation.answer import execute_query
    from generation.llm import get_llm_client

    engine = create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    try:
        if not db.query(Tenant).filter(Tenant.id == 1).first():
            db.add(Tenant(id=1, name="Ragify H0 Baseline", slug="ragify-h0-baseline", status="active"))
            db.commit()

        seed_info = seed_hallucination_regression_suite(db, tenant_id=1)
        print(
            f"[H0] Seeded suite_id={seed_info['suite_id']} items={seed_info['item_count']} "
            f"lint_failed_count={seed_info['lint']['lint_failed_count']}"
        )
        print("[H0] Category counts:", json.dumps(seed_info["category_counts"], sort_keys=True))
        print("[H0] Split counts:", json.dumps(seed_info["split_counts"], sort_keys=True))

        # Execute runs according to selected phase
        extra_meta = {}
        if args.phase == "h1_ab":
            # 1. Full 96-item paired A/B (retrieval + router + structured, 0 LLM calls)
            var_h0 = {"strategy": "auto", "top_k": 5, "use_rerank": False, "cache_threshold": 0.96, "condense": {"enabled": False}}
            var_h1 = {"strategy": "auto", "top_k": 5, "use_rerank": False, "cache_threshold": 0.96, "condense": {"enabled": True, "max_history_turns": 4}}

            run_a = EvalRun(
                tenant_id=1,
                suite_id=seed_info["suite_id"],
                name="h1_ab_96_condense_off",
                variant=var_h0,
                config_hash=_cfg_hash(var_h0) + "_ret",
                generate=False,
                judge=False,
                include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False},
                judge_llm={},
                status="queued",
                seed=42,
            )
            run_b = EvalRun(
                tenant_id=1,
                suite_id=seed_info["suite_id"],
                name="h1_ab_96_condense_on",
                variant=var_h1,
                config_hash=_cfg_hash(var_h1) + "_ret",
                generate=False,
                judge=False,
                include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False},
                judge_llm={},
                status="queued",
                seed=42,
            )
            db.add(run_a)
            db.add(run_b)
            db.commit()
            db.refresh(run_a)
            db.refresh(run_b)

            execute_eval_run(db=db, run_id=run_a.id)
            execute_eval_run(db=db, run_id=run_b.id)

            rep_a = generate_run_report(db, run_a.id, split="all")
            rep_b = generate_run_report(db, run_b.id, split="all")
            run_ids = [run_a.id, run_b.id]
            reports = {"ab_96_condense_off": rep_a, "ab_96_condense_on": rep_b}
            print(f"[H1 A/B] Completed 96-item Run {run_a.id} (off) & Run {run_b.id} (on)")

            # 2. If --live, also run live Gemini paired comparison on follow-up slice (8 items)
            if args.live:
                from db import EvalItem
                from evaluation.engine import create_eval_suite, import_suite_items
                followup_items = [
                    it for it in db.query(EvalItem).filter(EvalItem.suite_id == seed_info["suite_id"]).order_by(EvalItem.position).all()
                    if "cat:followup_history" in (it.tags or [])
                ]
                f_suite = create_eval_suite(
                    db=db,
                    name="h1_followup_slice_live",
                    source_ids=seed_info["source_ids"],
                    description="Follow-up live A/B slice",
                    tenant_id=1,
                )
                import_suite_items(db, f_suite.id, [
                    {
                        "question": it.question,
                        "item_type": it.item_type,
                        "expected_route": it.expected_route,
                        "expected_facts": it.expected_facts,
                        "expected_evidence": it.expected_evidence,
                        "expected_value": it.expected_value,
                        "reference_answer": it.reference_answer,
                        "origin": it.origin,
                        "reviewed": it.reviewed,
                        "split": it.split,
                        "tags": it.tags,
                    }
                    for it in followup_items
                ])
                llm_client = get_llm_client()
                tracker = CallBudgetTracker(max_calls=args.budget)
                run_fa = EvalRun(
                    tenant_id=1, suite_id=f_suite.id, name="h1_followup_live_off", variant=var_h0,
                    config_hash=_cfg_hash(var_h0) + "_flive", generate=True, judge=False, include_unreviewed=True,
                    llm={"provider": getattr(llm_client, "provider", "gemini"), "model": getattr(llm_client, "model_name", None), "mock": False},
                    judge_llm={}, status="queued", seed=42,
                )
                run_fb = EvalRun(
                    tenant_id=1, suite_id=f_suite.id, name="h1_followup_live_on", variant=var_h1,
                    config_hash=_cfg_hash(var_h1) + "_flive", generate=True, judge=False, include_unreviewed=True,
                    llm={"provider": getattr(llm_client, "provider", "gemini"), "model": getattr(llm_client, "model_name", None), "mock": False},
                    judge_llm={}, status="queued", seed=42,
                )
                db.add(run_fa)
                db.add(run_fb)
                db.commit()
                db.refresh(run_fa)
                db.refresh(run_fb)
                execute_eval_run(db=db, run_id=run_fa.id, llm_client=llm_client, budget_tracker=tracker)
                execute_eval_run(db=db, run_id=run_fb.id, llm_client=llm_client, budget_tracker=tracker)
                reports["followup_live_off"] = generate_run_report(db, run_fa.id, split="all")
                reports["followup_live_on"] = generate_run_report(db, run_fb.id, split="all")
                run_ids.extend([run_fa.id, run_fb.id])
                print(f"[H1 A/B Live Follow-up] Completed Run {run_fa.id} (off) & Run {run_fb.id} (on)")
        elif args.phase == "h2_ab":
            import numpy as np
            from db import EvalResult

            var_before = {
                "strategy": "auto",
                "strategy_default": "hybrid",
                "top_k": 5,
                "use_rerank": False,
                "rerank_all_routes": False,
                "candidates_n": 20,
                "gate_mode": "legacy",
                "cache_threshold": 0.96,
                "condense": {"enabled": True, "max_history_turns": 4},
            }
            var_after = {
                "strategy": "auto",
                "top_k": 5,
                "use_rerank": True,
                "rerank_all_routes": True,
                "candidates_n": 30,
                "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
                "gate_mode": "calibrated",
                "cache_threshold": 0.96,
                "condense": {"enabled": True, "max_history_turns": 4},
            }

            run_a = EvalRun(
                tenant_id=1,
                suite_id=seed_info["suite_id"],
                name="h2_ab_96_before_legacy",
                variant=var_before,
                config_hash=_cfg_hash(var_before) + "_h2a",
                generate=False,
                judge=False,
                include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False},
                judge_llm={},
                status="queued",
                seed=42,
            )
            run_b = EvalRun(
                tenant_id=1,
                suite_id=seed_info["suite_id"],
                name="h2_ab_96_after_calibrated",
                variant=var_after,
                config_hash=_cfg_hash(var_after) + "_h2b",
                generate=False,
                judge=False,
                include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False},
                judge_llm={},
                status="queued",
                seed=42,
            )
            db.add(run_a)
            db.add(run_b)
            db.commit()
            db.refresh(run_a)
            db.refresh(run_b)

            execute_eval_run(db=db, run_id=run_a.id)
            execute_eval_run(db=db, run_id=run_b.id)

            rep_a = generate_run_report(db, run_a.id, split="all")
            rep_b = generate_run_report(db, run_b.id, split="all")
            run_ids = [run_a.id, run_b.id]
            reports = {"ab_96_before_legacy": rep_a, "ab_96_after_calibrated": rep_b}

            def _lat_and_cv(rid: int):
                rows = db.query(EvalResult).filter(EvalResult.run_id == rid).order_by(EvalResult.item_id).all()
                tots = [float((r.latency_ms or {}).get("total") or 0.0) for r in rows]
                rr_lats = [float((r.latency_ms or {}).get("rerank") or 0.0) for r in rows if (r.latency_ms or {}).get("rerank")]
                # Stratified 5-fold CV over dev items
                from db import EvalItem
                items_map = {it.id: it for it in db.query(EvalItem).filter(EvalItem.suite_id == seed_info["suite_id"]).all()}
                ans_rows = [r for r in rows if items_map.get(r.item_id) and items_map[r.item_id].item_type == "answerable"]
                un_rows = [r for r in rows if items_map.get(r.item_id) and items_map[r.item_id].item_type == "unanswerable"]
                fold_stats = []
                for f in range(5):
                    af = [r for i, r in enumerate(ans_rows) if i % 5 == f]
                    uf = [r for i, r in enumerate(un_rows) if i % 5 == f]
                    tp_un = sum(1 for r in uf if r.status == "insufficient_evidence")
                    fp_ans = sum(1 for r in af if r.status == "insufficient_evidence")
                    abs_rec = tp_un / len(uf) if uf else 0.0
                    abs_prec = tp_un / (tp_un + fp_ans) if (tp_un + fp_ans) > 0 else 1.0
                    ans_rec = (len(af) - fp_ans) / len(af) if af else 1.0
                    fold_stats.append({
                        "fold": f,
                        "abstention_recall": round(abs_rec, 4),
                        "abstention_precision": round(abs_prec, 4),
                        "answerable_recall": round(ans_rec, 4),
                    })
                return {
                    "latency_total_p50_ms": round(float(np.percentile(tots, 50)), 2) if tots else 0.0,
                    "latency_total_p95_ms": round(float(np.percentile(tots, 95)), 2) if tots else 0.0,
                    "latency_rerank_p50_ms": round(float(np.percentile(rr_lats, 50)), 2) if rr_lats else 0.0,
                    "dev_5fold_cv": {
                        "note": "dev-only stratified 5-fold CV (holdout n=0 pending user review of agent_drafted items)",
                        "folds": fold_stats,
                        "mean_abstention_recall": round(float(np.mean([x["abstention_recall"] for x in fold_stats])), 4),
                        "std_abstention_recall": round(float(np.std([x["abstention_recall"] for x in fold_stats])), 4),
                        "mean_abstention_precision": round(float(np.mean([x["abstention_precision"] for x in fold_stats])), 4),
                        "mean_answerable_recall": round(float(np.mean([x["answerable_recall"] for x in fold_stats])), 4),
                    },
                }

            extra_meta["before_legacy_stats"] = _lat_and_cv(run_a.id)
            extra_meta["after_calibrated_stats"] = _lat_and_cv(run_b.id)
            print(f"[H2 A/B] Completed 96-item Run {run_a.id} (legacy) & Run {run_b.id} (calibrated)")
        elif args.phase == "h3_ab":
            import numpy as np
            from db import Chunk, IndexRun, PipelineConfig, EvalItem, EvalResult, SourceVersion
            from indexing.chunker import count_embedder_tokens, get_embedder_max_tokens
            from routers.indexing import perform_indexing
            from retrieval.pipeline import execute_pipeline
            from retrieval.context import ContextConfig, assemble_context_chunks
            import config as cfg

            # 1. Build explicit v1 (chunker-v1 legacy) vs v2 (chunker-v2-tok rechunk creating SourceVersion v2)
            # Note seed_hallucination_regression_suite indexed v1 using default chunker-v2-tok;
            # Build clean comparison runs using perform_indexing on each source:
            v1_runs = {}
            v2_runs = {}
            max_ver_before = {}
            max_ver_after = {}
            for sid in seed_info["source_ids"]:
                # Explicit v1 legacy index run on version 1
                r_v1 = perform_indexing(
                    db=db, source_id=sid, version=1,
                    chunk_size=800, chunk_overlap=120,
                    chunk_strategy="paragraph", chunker_version="chunker-v1",
                )
                v1_runs[str(sid)] = r_v1.id
                max_ver_before[sid] = db.query(SourceVersion).filter(SourceVersion.source_id == sid).count()
                # Re-chunking with different chunker_version automatically creates immutable SourceVersion v2!
                r_v2 = perform_indexing(
                    db=db, source_id=sid,
                    chunk_size=800, chunk_overlap=120,
                    chunk_strategy="paragraph", chunker_version="chunker-v2-tok",
                    rechunk=True,
                )
                v2_runs[str(sid)] = r_v2.id
                max_ver_after[sid] = db.query(SourceVersion).filter(SourceVersion.source_id == sid).count()

            def _hist(run_map: dict):
                rids = list(run_map.values())
                chs = db.query(Chunk).filter(Chunk.index_run_id.in_(rids)).all()
                limit = get_embedder_max_tokens(cfg.EMBED_MODEL)
                toks = []
                for ch in chs:
                    m = ch.metadata_ if isinstance(ch.metadata_, dict) else {}
                    t_str = m.get("embedded_content") or ch.content
                    toks.append(count_embedder_tokens(t_str, cfg.EMBED_MODEL))
                arr = np.array(toks, dtype=np.int32)
                return {
                    "chunk_count": len(toks),
                    "embedder_limit": limit,
                    "min_tokens": int(arr.min()) if len(arr) else 0,
                    "p50_tokens": round(float(np.percentile(arr, 50)), 1) if len(arr) else 0.0,
                    "p95_tokens": round(float(np.percentile(arr, 95)), 1) if len(arr) else 0.0,
                    "max_tokens": int(arr.max()) if len(arr) else 0,
                    "overflow_gt_limit_count": int(sum(1 for t in toks if t > limit)),
                }

            spec_before = {
                "router_enabled": True,
                "structured_route_enabled": True,
                "strategy_default": "hybrid",
                "condense": {"enabled": True, "max_history_turns": 4},
                "gate": {"mode": "calibrated", "rerank_all_routes": False, "candidates_n": 30},
                "context": {
                    "chunker_version": "chunker-v1",
                    "neighbor_mode": "legacy_blind",
                    "lost_in_middle_reorder": False,
                    "provenance_gate_weighting": False,
                },
            }
            spec_after = {
                "router_enabled": True,
                "structured_route_enabled": True,
                "strategy_default": "hybrid",
                "condense": {"enabled": True, "max_history_turns": 4},
                "gate": {"mode": "calibrated", "rerank_all_routes": False, "candidates_n": 30},
                "context": {
                    "chunker_version": "chunker-v2-tok",
                    "neighbor_mode": "section_aware",
                    "lost_in_middle_reorder": True,
                    "provenance_gate_weighting": True,
                },
            }
            pc_before = PipelineConfig(
                tenant_id=1, name="h3_before_pc", kind="baseline",
                source_ids=seed_info["source_ids"],
                spec=spec_before,
                spec_hash=_cfg_hash(spec_before),
                index_runs=v1_runs,
            )
            pc_after = PipelineConfig(
                tenant_id=1, name="h3_after_pc", kind="recommended",
                source_ids=seed_info["source_ids"],
                spec=spec_after,
                spec_hash=_cfg_hash(spec_after),
                index_runs=v2_runs,
            )
            db.add(pc_before)
            db.add(pc_after)
            db.commit()
            db.refresh(pc_before)
            db.refresh(pc_after)

            var_a = {
                "strategy": "auto", "top_k": 5, "use_rerank": False, "rerank_all_routes": False,
                "pipeline_config_id": pc_before.id, "strategy_default": "hybrid",
                "chunker_version": "chunker-v1", "neighbor_mode": "legacy_blind", "lost_in_middle_reorder": False,
            }
            var_b = {
                "strategy": "auto", "top_k": 5, "use_rerank": False, "rerank_all_routes": False,
                "pipeline_config_id": pc_after.id, "strategy_default": "hybrid",
                "chunker_version": "chunker-v2-tok", "neighbor_mode": "section_aware", "lost_in_middle_reorder": True,
            }

            run_a = EvalRun(
                tenant_id=1, suite_id=seed_info["suite_id"], name="h3_ab_96_before_context",
                variant=var_a, config_hash=_cfg_hash(var_a) + "_h3a",
                generate=False, judge=False, include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False}, judge_llm={},
                status="queued", seed=42,
            )
            run_b = EvalRun(
                tenant_id=1, suite_id=seed_info["suite_id"], name="h3_ab_96_after_context",
                variant=var_b, config_hash=_cfg_hash(var_b) + "_h3b",
                generate=False, judge=False, include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False}, judge_llm={},
                status="queued", seed=42,
            )
            db.add(run_a)
            db.add(run_b)
            db.commit()
            db.refresh(run_a)
            db.refresh(run_b)

            execute_eval_run(db=db, run_id=run_a.id)
            execute_eval_run(db=db, run_id=run_b.id)

            rep_a = generate_run_report(db, run_a.id, split="all")
            rep_b = generate_run_report(db, run_b.id, split="all")
            run_ids = [run_a.id, run_b.id]
            reports = {"ab_96_before_context": rep_a, "ab_96_after_context": rep_b}

            # Adjacent-record confusion & row-neighbor leakage check (n=8)
            adj_items = [
                it for it in db.query(EvalItem).filter(EvalItem.suite_id == seed_info["suite_id"]).order_by(EvalItem.position).all()
                if "cat:adjacent_record" in (it.tags or [])
            ]
            v1_list = list(v1_runs.values())
            v2_list = list(v2_runs.values())
            adj_audit = {"before": {"n": len(adj_items), "row_neighbor_expanded": 0, "top1_exact_match": 0},
                         "after": {"n": len(adj_items), "row_neighbor_expanded": 0, "top1_exact_match": 0}}
            for it in adj_items:
                exp_key = None
                for ev in (it.expected_evidence or []):
                    if isinstance(ev, dict) and ev.get("row_key"):
                        exp_key = ev["row_key"]
                # Before (v1 + legacy_blind)
                ch_a, _, _, _ = execute_pipeline(db=db, question=it.question, source_ids=seed_info["source_ids"], index_run_ids=v1_list, strategy="hybrid", top_k=5)
                if ch_a and exp_key and exp_key in (ch_a[0].get("content") or ""):
                    adj_audit["before"]["top1_exact_match"] += 1
                as_a, _ = assemble_context_chunks(db, ch_a, ctx_cfg=ContextConfig(neighbor_mode="legacy_blind", lost_in_middle_reorder=False))
                if any(c.get("enrichment_chunk_ids") for c in as_a):
                    adj_audit["before"]["row_neighbor_expanded"] += 1
                # After (v2 + section_aware)
                ch_b, _, _, _ = execute_pipeline(db=db, question=it.question, source_ids=seed_info["source_ids"], index_run_ids=v2_list, strategy="hybrid", top_k=5)
                if ch_b and exp_key and exp_key in (ch_b[0].get("content") or ""):
                    adj_audit["after"]["top1_exact_match"] += 1
                as_b, _ = assemble_context_chunks(db, ch_b, ctx_cfg=ContextConfig(neighbor_mode="section_aware", lost_in_middle_reorder=True))
                if any(c.get("enrichment_chunk_ids") for c in as_b):
                    adj_audit["after"]["row_neighbor_expanded"] += 1

            extra_meta["chunk_size_histogram"] = {
                "chunker_v1_800chars": _hist(v1_runs),
                "chunker_v2_200tokens": _hist(v2_runs),
            }
            extra_meta["rechunk_source_versions"] = {
                "versions_before_rechunk": max_ver_before,
                "versions_after_rechunk": max_ver_after,
            }
            extra_meta["adjacent_record_confusion_audit"] = adj_audit
            print(f"[H3 A/B] Completed 96-item Run {run_a.id} (v1) & Run {run_b.id} (v2) + token histogram & adjacent_record audit")
        elif args.phase == "h4_ab":
            from db import EvalItem
            from indexing.embedder import get_embedder
            from generation.cache import extract_query_signature, has_identifiers, signatures_compatible, _cosine_sim

            # 1. Threshold sweep over cache_attack pairs (n=8 pairs) & true semantic paraphrases (n=6 pairs)
            emb = get_embedder()
            attack_items = [
                it for it in db.query(EvalItem).filter(EvalItem.suite_id == seed_info["suite_id"]).order_by(EvalItem.position).all()
                if "cat:cache_attack" in (it.tags or [])
            ]
            by_pair = {}
            for it in attack_items:
                ptag = next((t for t in (it.tags or []) if str(t).startswith("pair:")), None)
                if ptag:
                    by_pair.setdefault(ptag, []).append(it)
            attack_pairs = []
            for ptag, pair_its in sorted(by_pair.items()):
                if len(pair_its) >= 2:
                    a, b = pair_its[0], pair_its[1]
                    sim = _cosine_sim(emb.embed_query(a.question), emb.embed_query(b.question))
                    attack_pairs.append({
                        "pair": ptag,
                        "q1": a.question,
                        "q2": b.question,
                        "route1": a.expected_route,
                        "route2": b.expected_route,
                        "sim": round(sim, 4),
                        "has_id": has_identifiers(a.question) or has_identifiers(b.question),
                        "guard_ok": signatures_compatible(extract_query_signature(a.question), extract_query_signature(b.question))[0],
                        "guard_reason": signatures_compatible(extract_query_signature(a.question), extract_query_signature(b.question))[1],
                    })

            paraphrase_pairs_raw = [
                ("para_1", "How many days of paid annual leave do permanent employees receive?", "What is the annual paid leave allowance for permanent employees?"),
                ("para_2", "How long is the probation period for newly hired engineers?", "What is the duration of engineer probation period?"),
                ("para_3", "What is the maximum carryover limit for unused annual leave?", "How many unused annual leave days can carry over to next year?"),
                ("para_4", "What is the whistleblower hotline extension for ethics reporting?", "Which extension number is the anonymous whistleblower compliance hotline?"),
                ("para_5", "What are the standard core collaboration hours?", "During which hours are standard core collaboration hours scheduled?"),
                ("para_6", "What is the P1 incident response SLA for production APIs?", "How fast is the P1 incident response time for production APIs?"),
            ]
            para_pairs = []
            for pid, q1, q2 in paraphrase_pairs_raw:
                sim = _cosine_sim(emb.embed_query(q1), emb.embed_query(q2))
                g_ok, g_reason = signatures_compatible(extract_query_signature(q1), extract_query_signature(q2))
                para_pairs.append({"pair": pid, "q1": q1, "q2": q2, "sim": round(sim, 4), "guard_ok": g_ok, "guard_reason": g_reason})

            sweep = []
            for th in [0.85, 0.88, 0.90, 0.92, 0.94, 0.96, 0.98]:
                leg_fh = sum(1 for p in attack_pairs if p["sim"] >= th)
                h4_fh = sum(1 for p in attack_pairs if p["sim"] >= th and (not p["has_id"]) and p["route1"] != "exact" and p["route2"] != "exact" and p["guard_ok"])
                para_hit = sum(1 for p in para_pairs if p["sim"] >= th and p["guard_ok"])
                sweep.append({
                    "threshold": th,
                    "legacy_cache_false_hit_rate": round(leg_fh / len(attack_pairs), 4),
                    "legacy_false_hits": leg_fh,
                    "h4_cache_false_hit_rate": round(h4_fh / len(attack_pairs), 4),
                    "h4_false_hits": h4_fh,
                    "true_paraphrase_hit_rate": round(para_hit / len(para_pairs), 4),
                    "true_paraphrase_hits": para_hit,
                })

            # 2. Full 96-item paired A/B: Before H4 (legacy cache) vs After H4 (hardened cache @ measured 0.92/0.94/0.96 -> 0.92 maximizes paraphrase hits with 0 false hits!)
            best_candidates = [s for s in sweep if s["h4_cache_false_hit_rate"] == 0.0]
            best_row = max(best_candidates, key=lambda s: (s["true_paraphrase_hit_rate"], s["threshold"])) if best_candidates else sweep[-2]
            chosen_th = best_row["threshold"]

            var_before = {
                "strategy": "auto", "strategy_default": "hybrid", "top_k": 5,
                "use_rerank": False, "rerank_all_routes": False,
                "cache": {"mode": "legacy", "threshold": 0.96, "entity_guard_enabled": False, "bypass_exact_route": False, "bypass_identifier_queries": False},
                "condense": {"enabled": True, "max_history_turns": 4},
            }
            var_after = {
                "strategy": "auto", "strategy_default": "hybrid", "top_k": 5,
                "use_rerank": False, "rerank_all_routes": False,
                "cache": {"mode": "hardened", "threshold": chosen_th, "threshold_calibration": "h4_attack_sweep_v1", "entity_guard_enabled": True, "bypass_exact_route": True, "bypass_identifier_queries": True, "exact_match_first": True},
                "condense": {"enabled": True, "max_history_turns": 4},
            }
            run_a = EvalRun(
                tenant_id=1, suite_id=seed_info["suite_id"], name="h4_ab_96_before_legacy_cache",
                variant=var_before, config_hash=_cfg_hash(var_before) + "_h4a",
                generate=False, judge=False, include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False}, judge_llm={},
                status="queued", seed=42,
            )
            run_b = EvalRun(
                tenant_id=1, suite_id=seed_info["suite_id"], name="h4_ab_96_after_hardened_cache",
                variant=var_after, config_hash=_cfg_hash(var_after) + "_h4b",
                generate=False, judge=False, include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False}, judge_llm={},
                status="queued", seed=42,
            )
            db.add(run_a)
            db.add(run_b)
            db.commit()
            db.refresh(run_a)
            db.refresh(run_b)

            execute_eval_run(db=db, run_id=run_a.id)
            execute_eval_run(db=db, run_id=run_b.id)
            rep_a = generate_run_report(db, run_a.id, split="all")
            rep_b = generate_run_report(db, run_b.id, split="all")
            run_ids = [run_a.id, run_b.id]
            reports = {"ab_96_before_legacy_cache": rep_a, "ab_96_after_hardened_cache": rep_b}

            extra_meta["threshold_sweep"] = sweep
            extra_meta["chosen_threshold"] = chosen_th
            extra_meta["attack_pair_details"] = attack_pairs
            extra_meta["paraphrase_pair_details"] = para_pairs
            print(f"[H4 A/B] Completed 96-item Run {run_a.id} (legacy) & Run {run_b.id} (hardened th={chosen_th})")
        else:
            # Run 1: Unchanged pipeline, retrieval + router + structured fast-path (0 LLM calls)
            var_ret = {"strategy": "auto", "top_k": 5, "use_rerank": False, "cache_threshold": 0.96}
            run_ret = EvalRun(
                tenant_id=1,
                suite_id=seed_info["suite_id"],
                name="h0_baseline_retrieval_auto",
                variant=var_ret,
                config_hash=_cfg_hash(var_ret),
                generate=False,
                judge=False,
                include_unreviewed=True,
                llm={"provider": None, "model": None, "mock": False},
                judge_llm={},
                status="queued",
                seed=42,
            )
            db.add(run_ret)
            db.commit()
            db.refresh(run_ret)
            execute_eval_run(db=db, run_id=run_ret.id)
            rep_ret = generate_run_report(db, run_ret.id, split="all")
            run_ids = [run_ret.id]
            reports = {"retrieval_auto": rep_ret}
            print(f"[H0] Completed Run {run_ret.id} (retrieval_auto): n={rep_ret['n']}")

            # Run 2 (optional --live): Unchanged pipeline with real LLM generation
            if args.live:
                llm_client = get_llm_client()
                tracker = CallBudgetTracker(max_calls=args.budget)
                var_gen = {"strategy": "auto", "top_k": 5, "use_rerank": False, "cache_threshold": 0.96}
                run_gen = EvalRun(
                    tenant_id=1,
                    suite_id=seed_info["suite_id"],
                    name="h0_baseline_live_generate",
                    variant=var_gen,
                    config_hash=_cfg_hash(var_gen) + "_gen",
                    generate=True,
                    judge=False,
                    include_unreviewed=True,
                    llm={
                        "provider": getattr(llm_client, "provider", "gemini"),
                        "model": getattr(llm_client, "model_name", None),
                        "mock": bool(getattr(llm_client, "is_mock", False)),
                    },
                    judge_llm={},
                    status="queued",
                    seed=42,
                )
                db.add(run_gen)
                db.commit()
                db.refresh(run_gen)
                execute_eval_run(db=db, run_id=run_gen.id, llm_client=llm_client, budget_tracker=tracker)
                rep_gen = generate_run_report(db, run_gen.id, split="all")
                run_ids.append(run_gen.id)
                reports["live_generate"] = rep_gen
                print(f"[H0] Completed Run {run_gen.id} (live_generate): status={run_gen.status} n={rep_gen['n']}")

        # Capture real redacted QueryTrace samples from execute_query()
        live_llm = get_llm_client() if args.live else None
        trace_samples = []
        probe_queries = [
            ("followup_history", "And what is his annual salary?", [{"role": "user", "content": "Tell me about employee EMP-101."}]),
            ("followup_hinglish", "Uski monthly fee kitni hai?", [{"role": "user", "content": "Contractor CON-205 Varun Sethi kis department me hai?"}]),
            ("topic_switch", "What is the probation period for newly hired engineers?", [{"role": "user", "content": "Tell me about employee EMP-101."}]),
        ]
        if live_llm is not None:
            for label, q_text, hist in probe_queries:
                res = execute_query(
                    db=db,
                    question=q_text,
                    source_ids=seed_info["source_ids"],
                    strategy="auto",
                    history=hist,
                    llm_client=live_llm,
                )
                tr = db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
                if tr:
                    trace_samples.append({
                        "label": label,
                        "trace_id": tr.trace_id,
                        "query_id": tr.query_id,
                        "raw_query": tr.raw_query,
                        "history_hash": tr.history_hash,
                        "condensed_query": tr.condensed_query,
                        "features": tr.features,
                        "route": tr.route,
                        "route_reason": tr.route_reason,
                        "cache_decision": tr.cache_decision,
                        "retrieved_chunks": (tr.retrieved_chunks or [])[:3],
                        "gate_inputs": tr.gate_inputs,
                        "gate_decision": tr.gate_decision,
                        "enrichment_chunk_ids": tr.enrichment_chunk_ids,
                        "final_prompt_chunk_ids": tr.final_prompt_chunk_ids,
                        "model_name": tr.model_name,
                        "model_params": tr.model_params,
                        "raw_llm_output": (tr.raw_llm_output[:240] + "...") if tr.raw_llm_output and len(tr.raw_llm_output) > 240 else tr.raw_llm_output,
                        "verifier_results": tr.verifier_results,
                        "final_status": tr.final_status,
                        "latency_ms": tr.latency_ms,
                        "pipeline_config_id": tr.pipeline_config_id,
                        "pipeline_config_version": tr.pipeline_config_version,
                    })

        scorecard_md = generate_markdown_scorecard(db, run_ids, split="all")

        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        prefix_map = {"h1_ab": "h1_condense_ab", "h2_ab": "h2_gate_ab", "h3_ab": "h3_context_ab", "h4_ab": "h4_cache_ab"}
        prefix = prefix_map.get(args.phase, "h0_baseline")
        (out_dir / f"{prefix}_scorecard.md").write_text(scorecard_md, encoding="utf-8")
        payload = {
            "suite": {
                "suite_id": seed_info["suite_id"],
                "suite_hash": seed_info.get("suite_hash"),
                "item_count": seed_info["item_count"],
                "category_counts": seed_info.get("category_counts", {}),
                "split_counts": seed_info.get("split_counts", {}),
                "lint": seed_info["lint"],
            },
            "run_ids": run_ids,
            "reports": reports,
            "extra": extra_meta,
            "trace_samples": trace_samples,
        }
        (out_dir / f"{prefix}_report.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        print(f"[{args.phase.upper()}] Saved artifacts to {out_dir}")
        return 0
    finally:
        db.close()
        engine.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
