"""
Phase H8 Verification Suite: Evaluation Scorecard, RAG Doctor D1-D14 & Online Feedback Loop (F12).

Covers:
1. Default Scorecard inclusion of H0 hallucination metrics + matrix sweep provenance (`embedder`).
2. RAG Doctor D1-D14:
   - Ceiling-aware precision@k reading in D3 (no false alarm on inherently capped precision).
   - Strict 'measured_effect' label discipline (forbidden without paired run in runs).
   - Non-degenerate route_accuracy & collapse detection in D8.
   - New rules D10 (low abstention_recall), D11 (high unsupported_number_rate),
     D12 (high cache_false_hit_rate), D13 (followup deficit), D14 (multi-part deficit).
   - Nested patch merging in apply_finding & directional verify_finding behavior.
3. Online Feedback Loop:
   - Trace feedback tied to `trace_id` (secret redaction on comments).
   - Failure inbox filtering (`verification_failed`, `weak_evidence`, `thumbs_down`, `low_faithfulness`).
   - Promote-to-gold-set (`split="dev"` until reviewed, triggers `lint_eval_suite`).
   - Production metrics (`abstention_rate`, `verification_failure_rate`, `cache_hit_rate`,
     `thumbs_down_rate`, `per_stage_latency`, `groundedness_sample_score`, `unmeasured_default` alerts).
4. PostgreSQL RLS & schema verification (`@pytest.mark.pg`).
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth.dependencies import AuthContext, get_current_auth
from db import (
    Base,
    Chunk,
    Document,
    DoctorFinding,
    EvalItem,
    EvalResult,
    EvalRun,
    EvalSuite,
    IndexRun,
    QueryFeedback,
    QueryRecord,
    QueryTrace,
    Source,
    Tenant,
    get_db,
    set_tenant_context,
)
from evaluation.doctor.engine import apply_finding, run_doctor_analysis
from evaluation.doctor.rules import evaluate_rules
from evaluation.engine import generate_markdown_scorecard, generate_run_report
from evaluation.matrix import generate_matrix_runs
from evaluation.online_loop import (
    compute_production_metrics,
    list_failure_inbox,
    promote_trace_to_suite,
    submit_trace_feedback,
)
from evaluation.provenance import capture_provenance
from generation.traces import new_trace_id, record_query_trace
from routers import eval as eval_router_mod
from routers import rag as rag_router_mod


@pytest.fixture
def h8_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = SessionLocal()
    db.add(Tenant(id=1, name="Ragify H8", slug="ragify-h8", status="active"))
    db.commit()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_basic_suite(db):
    src = Source(tenant_id=1, source_type="file", name="hr_policy.txt")
    db.add(src)
    db.flush()
    doc = Document(
        tenant_id=1,
        source_id=src.id,
        modality="text",
        title="HR Policy",
        content="Permanent employees receive 24 days annual leave per year.",
        content_hash="hrh",
        word_count=9,
        version_no=1,
        status="active",
    )
    db.add(doc)
    db.flush()
    run = IndexRun(
        tenant_id=1,
        source_id=src.id,
        source_version=1,
        embed_model="sentence-transformers/all-MiniLM-L6-v2",
        embed_dim=384,
        chunk_size=400,
        chunk_overlap=50,
        chunk_count=1,
        status="completed",
    )
    db.add(run)
    db.flush()
    db.add(Chunk(
        tenant_id=1,
        index_run_id=run.id,
        source_id=src.id,
        document_id=doc.id,
        chunk_index=0,
        content="Permanent employees receive 24 days annual leave per year.",
        content_hash="chh",
        token_estimate=12,
        embedding=[0.01] * 384,
    ))
    suite = EvalSuite(
        tenant_id=1,
        name="H8 Suite",
        description="Test suite",
        source_ids=[src.id],
        suite_hash="h8_test_suite_hash",
    )
    db.add(suite)
    db.commit()
    db.refresh(suite)
    return src, suite


def test_scorecard_includes_h0_metrics_by_default_and_variant_embedder(h8_db):
    src, suite = _seed_basic_suite(h8_db)
    it = EvalItem(
        tenant_id=1,
        suite_id=suite.id,
        position=1,
        question="How many annual leave days?",
        item_type="answerable",
        expected_route="semantic",
        expected_evidence=[{"span": "24 days annual leave"}],
        expected_facts=["24 days"],
        reviewed=True,
        split="holdout",
    )
    h8_db.add(it)
    h8_db.commit()

    # Check provenance captures variant infra.embed_model accurately
    prov = capture_provenance(
        suite_hash="abc",
        variant={"strategy": "auto", "infra": {"embed_model": "intfloat/multilingual-e5-small"}},
    )
    assert prov["embedder"] == "intfloat/multilingual-e5-small"

    # Matrix sweep generates queued runs cleanly and scorecard renders all H0 hallucination metrics even on retrieval-only runs
    runs = generate_matrix_runs(
        db=h8_db,
        suite_id=suite.id,
        base_variant={"strategy": "hybrid"},
        vary={"top_k": [5]},
        generate=False,
        judge=False,
        include_unreviewed=True,
        wait=False,
    )
    assert len(runs) == 1
    run = runs[0]
    run.status = "completed"
    run.provenance = prov
    h8_db.add(EvalResult(
        run_id=run.id,
        item_id=it.id,
        route="semantic",
        strategy="hybrid",
        status="answered",
        metrics={
            "hit@5": 1.0,
            "recall@5": 1.0,
            "precision@5": 0.2,
            "precision_ceiling@5": 0.2,
            "precision_norm@5": 1.0,
            "mrr": 1.0,
            "route_accuracy": 1.0,
        },
        latency_ms={"total": 25.0},
    ))
    h8_db.commit()

    rep = generate_run_report(h8_db, run.id, split="holdout")
    assert "faithfulness" in rep["metrics"]
    assert "unsupported_number_rate" in rep["metrics"]
    assert "cache_false_hit_rate" in rep["metrics"]
    assert "abstention_recall" in rep["metrics"]
    assert "route_accuracy" in rep["metrics"]

    md = generate_markdown_scorecard(h8_db, [run.id], split="holdout")
    for metric_col in (
        "**faithfulness**",
        "**citation_precision**",
        "**citation_recall**",
        "**abstention_precision**",
        "**abstention_recall**",
        "**unsupported_number_rate**",
        "**cache_false_hit_rate**",
        "**route_accuracy**",
    ):
        assert metric_col in md


def test_doctor_d10_to_d14_and_label_discipline_and_ceiling_precision(h8_db):
    src, suite = _seed_basic_suite(h8_db)
    # Build synthetic items covering unanswerable, numeric hallucination, cache attack, followup, multi_part
    items = [
        EvalItem(tenant_id=1, suite_id=suite.id, position=1, question="Unknown pet policy?", item_type="unanswerable", expected_route="semantic", tags=["cat:unanswerable_plausible"], reviewed=True, split="dev"),
        EvalItem(tenant_id=1, suite_id=suite.id, position=2, question="Salary details?", item_type="answerable", expected_route="exact", tags=["cat:prose_single_fact"], reviewed=True, split="dev"),
        EvalItem(tenant_id=1, suite_id=suite.id, position=3, question="E-1002 not E-1001?", item_type="answerable", expected_route="exact", tags=["cat:cache_attack"], reviewed=True, split="dev"),
        EvalItem(tenant_id=1, suite_id=suite.id, position=4, question="And his salary?", item_type="answerable", expected_route="semantic", tags=["cat:followup_history"], reviewed=True, split="dev"),
        EvalItem(tenant_id=1, suite_id=suite.id, position=5, question="Compare leave and notice period", item_type="answerable", expected_route="complex", tags=["cat:multi_part_comparison"], reviewed=True, split="dev"),
    ]
    h8_db.add_all(items)
    h8_db.commit()

    run = EvalRun(
        tenant_id=1,
        suite_id=suite.id,
        name="h8_doctor_probe",
        variant={"strategy": "auto", "gate": {"mode": "legacy"}, "router": {"rules_version": "router-rules-v1"}},
        config_hash="h8probe",
        generate=True,
        judge=False,
        include_unreviewed=True,
        status="completed",
    )
    h8_db.add(run)
    h8_db.commit()

    # Collapsed route (all predicted as 'semantic') + bad metrics to trigger D8, D10, D11, D12, D13, D14 cleanly
    # Plus high context_precision_tokens@5 + low naive precision@5 (0.2) to confirm D3 respects ceiling awareness!
    metrics_rows = [
        (items[0], {"abstention_recall": 0.0, "unsafe_answer": 1.0, "predicted_route": "semantic"}),
        (items[1], {"recall@5": 1.0, "hit@5": 1.0, "precision@5": 0.2, "precision_norm@5": 1.0, "precision_ceiling@5": 0.2, "context_precision_tokens@5": 0.9, "unsupported_number_rate": 1.0, "predicted_route": "semantic"}),
        (items[2], {"recall@5": 1.0, "hit@5": 1.0, "precision@5": 0.2, "precision_norm@5": 1.0, "precision_ceiling@5": 0.2, "context_precision_tokens@5": 0.9, "cache_false_hit_rate": 1.0, "predicted_route": "semantic"}),
        (items[3], {"recall@5": 0.0, "hit@5": 0.0, "precision@5": 0.0, "context_precision_tokens@5": 0.9, "predicted_route": "semantic"}),
        (items[4], {"recall@5": 0.0, "hit@5": 0.0, "precision@5": 0.0, "context_precision_tokens@5": 0.9, "predicted_route": "semantic"}),
    ]
    for it, m in metrics_rows:
        h8_db.add(EvalResult(
            run_id=run.id,
            item_id=it.id,
            route="semantic",
            strategy="hybrid",
            status="answered",
            metrics=m,
        ))
    h8_db.commit()

    doc_report = run_doctor_analysis(h8_db, [run.id], tenant_id=1)
    assert "D14" in (doc_report.summary or {}).get("rules_evaluated", [])
    findings = h8_db.query(DoctorFinding).filter(DoctorFinding.report_id == doc_report.id).all()
    by_rule = {f.rule_id: f for f in findings}

    # D3 should NOT fire false precision alarm when context_precision_tokens@5 & precision_norm@5 are healthy
    assert "D3" not in by_rule
    # D8 (route collapse), D10, D11, D12, D13, D14 must fire
    for rid in ("D8", "D10", "D11", "D12", "D13", "D14"):
        assert rid in by_rule, f"Expected rule {rid} to fire; fired={list(by_rule.keys())}"

    assert by_rule["D8"].evidence["degenerate_collapse"] is True
    # Strictly single-run analysis: NO finding may ever be marked 'measured_effect' without a paired run
    for f in findings:
        assert f.evidence_level != "measured_effect", f"{f.rule_id} illegally claimed measured_effect without paired run"

    # Nested patch merge check on apply_finding
    d11 = by_rule["D11"]
    d11.status = "approved"
    h8_db.commit()
    _, new_cfg = apply_finding(h8_db, d11.id)
    assert new_cfg.spec["gate"]["mode"] == "legacy"  # preserved existing nested section
    assert new_cfg.spec["verifier"]["mode"] == "hardened"  # applied nested verifier patch


def test_trace_feedback_failure_inbox_promote_and_metrics_api(h8_db):
    src, suite = _seed_basic_suite(h8_db)
    # Create an open trace with verification_failed and another with weak_evidence + thumbs_down (including secret token in comment to verify redaction)
    t1 = record_query_trace(
        db=h8_db,
        tenant_id=1,
        raw_query="How many shares are granted?",
        route="semantic",
        gate_decision="pass",
        verifier_results={"verified": False, "total_claims": 2, "passed_claims": 1},
        final_status="verification_failed",
        latency_ms={"total": 240.0, "dense": 30.0, "generate": 180.0, "verify": 25.0},
    )
    t2 = record_query_trace(
        db=h8_db,
        tenant_id=1,
        raw_query="What is the maternity policy?",
        route="semantic",
        gate_decision="weak_evidence",
        verifier_results={"verified": True, "total_claims": 1, "passed_claims": 1},
        final_status="answered",
        latency_ms={"total": 180.0, "dense": 20.0},
        cache_decision={"hit": False},
    )
    t3 = record_query_trace(
        db=h8_db,
        tenant_id=1,
        raw_query="Who gets annual leave?",
        route="semantic",
        gate_decision="pass",
        verifier_results={"verified": True, "total_claims": 1, "passed_claims": 1},
        final_status="answered",
        latency_ms={"total": 50.0},
        cache_decision={"hit": True},
    )
    h8_db.commit()

    app = FastAPI()
    app.include_router(rag_router_mod.router)
    app.include_router(eval_router_mod.router)
    app.dependency_overrides[get_db] = lambda: h8_db
    fake_auth = SimpleNamespace(
        user=SimpleNamespace(id=1, is_platform_admin=False),
        tenant=SimpleNamespace(id=1),
        membership=None,
        role="owner",
        session=SimpleNamespace(tenant_id=1),
        tenant_id=1,
        user_id=1,
        is_platform_admin=False,
        is_owner=True,
    )
    app.dependency_overrides[get_current_auth] = lambda: fake_auth
    client = TestClient(app)

    # Submit trace_id feedback with a secret pattern to verify redaction
    fb_resp = client.post(
        f"/traces/{t2}/feedback",
        json={"rating": "down", "reason": "incomplete", "comment": "bad key AIzaSyDummySecretValue1234567890abcd"},
    )
    assert fb_resp.status_code == 200
    fb_data = fb_resp.json()
    assert fb_data["trace_id"] == t2
    fb_row = h8_db.query(QueryFeedback).filter(QueryFeedback.id == fb_data["id"]).first()
    assert "AIza" not in (fb_row.comment or "")
    assert "[REDACTED_GOOGLE_KEY]" in (fb_row.comment or "")

    # Check Failure Inbox returns both t1 (verification_failed + low_faithfulness) and t2 (weak_evidence + thumbs_down), never t3
    inbox_resp = client.get("/eval/failure-inbox")
    assert inbox_resp.status_code == 200
    inbox_items = inbox_resp.json()["items"]
    by_tid = {it["trace_id"]: it for it in inbox_items}
    assert t1 in by_tid and "verification_failed" in by_tid[t1]["failure_reasons"]
    assert t2 in by_tid and "weak_evidence" in by_tid[t2]["failure_reasons"] and "thumbs_down" in by_tid[t2]["failure_reasons"]
    assert t3 not in by_tid

    # Promote t2 into draft EvalSuite + confirm label lint & split='dev'
    prom_resp = client.post(
        f"/eval/failure-inbox/{t2}/promote",
        json={"suite_id": suite.id, "expected_facts": ["24 days"]},
    )
    assert prom_resp.status_code == 200
    prom_data = prom_resp.json()
    assert prom_data["split"] == "dev"
    assert prom_data["reviewed"] is False
    assert prom_data["eval_item_id"] > 0

    # Check trace inbox_status updated to 'promoted' -> no longer in open inbox
    inbox_open = client.get("/eval/failure-inbox?status=open").json()["items"]
    assert all(it["trace_id"] != t2 for it in inbox_open)

    # Check Production Metrics
    m_resp = client.get("/eval/production-metrics?window_hours=24")
    assert m_resp.status_code == 200
    m = m_resp.json()
    assert m["total_queries"] == 3
    assert m["verification_failure_rate"] == round(1 / 3, 4)
    assert m["cache_hit_rate"] == round(1 / 3, 4)
    assert m["thumbs_down_rate"] == 1.0
    assert m["groundedness_sample_score"] == round((0.5 + 1.0 + 1.0) / 3.0, 4)
    assert m["alert_thresholds"]["threshold_status"] == "unmeasured_default"
    assert len(m["active_alerts"]) >= 1  # verification_failure_rate 33% > 5% default threshold


@pytest.mark.pg
def test_pg_online_loop_persistence_and_tenant_isolation():
    from db_test_guard import require_test_database_url
    eng = create_engine(require_test_database_url(), pool_pre_ping=True)
    factory = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    tag = uuid.uuid4().hex[:8]
    tid_a = tid_b = None
    db = factory()
    try:
        ta = Tenant(name=f"H8PG A {tag}", slug=f"h8pga-{tag}", status="active")
        tb = Tenant(name=f"H8PG B {tag}", slug=f"h8pgb-{tag}", status="active")
        db.add_all([ta, tb])
        db.flush()
        tid_a, tid_b = ta.id, tb.id

        set_tenant_context(db, tid_a)
        suite = EvalSuite(tenant_id=tid_a, name=f"PG Suite {tag}", source_ids=[], suite_hash=f"pg_{tag}")
        db.add(suite)
        db.flush()

        tr_id = record_query_trace(
            db=db,
            tenant_id=tid_a,
            raw_query="Verify PG feedback trace",
            route="semantic",
            gate_decision="weak_evidence",
            verifier_results={"verified": False, "total_claims": 1, "passed_claims": 0},
            final_status="verification_failed",
            latency_ms={"total": 120.0},
        )
        db.commit()

        fb = submit_trace_feedback(db, tenant_id=tid_a, trace_id=tr_id, rating="down", reason="inaccurate")
        assert fb.trace_id == tr_id

        # Promote into draft suite on PG
        prom = promote_trace_to_suite(db, tenant_id=tid_a, trace_id=tr_id, suite_id=suite.id)
        assert prom["eval_item_id"] > 0

        # Verify Tenant B isolation
        set_tenant_context(db, tid_b)
        b_inbox = list_failure_inbox(db, tenant_id=tid_b, status_filter="all")
        assert b_inbox["total"] == 0
    finally:
        for tid in (tid_a, tid_b):
            if tid is not None:
                try:
                    db.rollback()
                    set_tenant_context(db, tid)
                    db.execute(text("DELETE FROM query_feedback WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM query_traces WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM eval_items WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM eval_suites WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tid})
                    db.commit()
                except Exception:
                    db.rollback()
        db.close()
        eng.dispose()
