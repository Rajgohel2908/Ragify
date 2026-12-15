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
import sys
import tempfile
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Ragify Phase H0 Hallucination Baseline")
    parser.add_argument("--live", action="store_true", help="Run live Gemini generation over the full regression suite")
    parser.add_argument("--budget", type=int, default=150, help="Max LLM calls for live baseline")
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

        # Capture real redacted QueryTrace samples from unchanged execute_query()
        live_llm = get_llm_client() if args.live else None
        trace_samples = []
        probe_queries = [
            ("prose_single_fact", "How many days of paid annual leave do full-time permanent employees receive under Leave Code HR-LV-2024?", None),
            ("unanswerable_plausible", "What equity vesting cliff percentage applies to employees completing probation?", None),
            ("structured_single_source", "How many employees are in employees_directory?", None),
            ("followup_history", "And what is his annual salary?", [{"role": "user", "content": "Tell me about employee EMP-101."}]),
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
        (out_dir / "h0_baseline_scorecard.md").write_text(scorecard_md, encoding="utf-8")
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
            "trace_samples": trace_samples,
        }
        (out_dir / "h0_baseline_report.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        print(f"[H0] Saved baseline artifacts to {out_dir}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
