"""
tests/test_phase_h0_baseline.py — Verification tests for Phase H0 (NO pipeline behaviour changes):

1. Migration 021 SQL (up and down) and QueryTrace ORM / TENANT_SCOPED_TABLES checks.
2. Trace secret redaction, history hashing, status mapping, and per-stage score extraction.
3. Backward-compatible `trace_id` emission across execute_query, execute_query_stream, and API routes.
4. Deterministic Phase H0 evaluation metrics (`faithfulness`, `unsupported_number_rate`,
   `abstention_precision`, `abstention_recall`, `answer_correctness`, `cache_false_hit_rate`,
   `route_accuracy`) + bootstrap aggregation + category_slices.
5. 96-item Hallucination Regression EvalSuite: all 11 categories (>=8 items), `agent_drafted`,
   `split=='dev'` (out of holdout until review), label lint `failing_items==0`, and end-to-end eval run.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db import (
    Base,
    TENANT_SCOPED_TABLES,
    ChatThread,
    ColumnRole,
    Document,
    EvalRun,
    IndexRun,
    QueryRecord,
    QueryTrace,
    Record,
    Source,
    SourceVersion,
    Tenant,
    get_db,
)
from evaluation.engine import execute_eval_run, generate_markdown_scorecard, generate_run_report
from evaluation.hallucination_suite import seed_hallucination_regression_suite
from evaluation.metrics import (
    compute_claim_faithfulness,
    compute_item_metrics,
    compute_unsupported_number_rate,
)
from generation.answer import execute_query, execute_query_stream
from generation.llm import FakeLLMClient
from generation.traces import (
    extract_retrieved_chunk_traces,
    hash_history,
    map_trace_final_status,
    redact_secrets,
)
from indexing.embedder import FakeEmbedder
from routers.indexing import perform_indexing
from main import app

client = TestClient(app)


@pytest.fixture
def h0_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Tenant(id=1, name="Default", slug="default", status="active"))
    db.commit()

    def _override_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db
    yield db
    app.dependency_overrides.pop(get_db, None)
    db.close()


@pytest.fixture
def h0_auth():
    from auth.dependencies import AuthContext, get_current_auth

    fake_auth = AuthContext(
        user=SimpleNamespace(id=1, email="h0@local", display_name="H0Tester", is_active=True, is_platform_admin=False),
        tenant=SimpleNamespace(id=1, name="Default", slug="default", plan="pro", status="active"),
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=None,
    )
    app.dependency_overrides[get_current_auth] = lambda: fake_auth
    yield fake_auth
    app.dependency_overrides.pop(get_current_auth, None)


def _seed_mini_kb(db):
    emb = FakeEmbedder(dim=384)
    text = (
        "Employees receive 24 days of paid annual leave per year under HR-LV-2024.\n\n"
        "Sick leave requires a medical certificate after 3 consecutive workdays.\n\n"
        "The compliance extension is EXT-8840 operating 24/7."
    )
    src = Source(tenant_id=1, name="hr_h0.md", source_type="file")
    db.add(src)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1, note="h0_test", profile={}))
    db.add(Document(tenant_id=1, source_id=src.id, modality="text", title="HR H0", page_number=1, content=text, word_count=len(text.split()), version_no=1, status="active", metadata_={"document_title": "HR H0"}))

    csv_src = Source(tenant_id=1, name="staff.csv", source_type="file")
    db.add(csv_src)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=csv_src.id, version_no=1, note="h0_test", profile={"columns": {"emp_id": {"role": "identifier"}, "salary": {"role": "numeric"}}}))
    db.add(Record(tenant_id=1, source_id=csv_src.id, version_no=1, row_index=1, data={"emp_id": "EMP-101", "salary": "145000"}, status="active"))
    db.add(Record(tenant_id=1, source_id=csv_src.id, version_no=1, row_index=2, data={"emp_id": "EMP-102", "salary": "122000"}, status="active"))
    db.add(ColumnRole(tenant_id=1, source_id=csv_src.id, column_name="emp_id", role="identifier", confirmed=True))
    db.add(ColumnRole(tenant_id=1, source_id=csv_src.id, column_name="salary", role="numeric", confirmed=True))
    db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        perform_indexing(db=db, source_id=src.id, chunk_size=120, chunk_overlap=0)
    return [src.id, csv_src.id], emb


def test_migration_files_up_down_and_orm_registration():
    mig_dir = Path(__file__).resolve().parent.parent / "migrations"
    up_sql = (mig_dir / "021_phase_h0_traces.sql").read_text(encoding="utf-8")
    down_sql = (mig_dir / "down" / "021_phase_h0_traces.down.sql").read_text(encoding="utf-8")

    assert "CREATE TABLE IF NOT EXISTS query_traces" in up_sql
    assert "ENABLE ROW LEVEL SECURITY" in up_sql
    assert "DROP TABLE IF EXISTS query_traces" in down_sql
    assert "query_traces" in TENANT_SCOPED_TABLES
    assert QueryTrace.__tablename__ == "query_traces"


def test_trace_redaction_and_status_helpers():
    payload = {
        "api_key": "should_hide",
        "auth_token": "tok_hide",
        "matched_token": "salary",
        "nested": {"Bearer": "Bearer abcdefghijk123456"},
        "text": "Using AIzaSyDummySecretKey1234567890123 and postgresql://user:supersecret@localhost:5432/db",
        "safe": "EMP-101 salary 145000",
    }
    red = redact_secrets(payload)
    assert red["api_key"] == "[REDACTED]"
    assert red["auth_token"] == "[REDACTED]"
    assert red["matched_token"] == "salary"
    assert "[REDACTED_GOOGLE_KEY]" in red["text"]
    assert "supersecret" not in red["text"]
    assert red["safe"] == "EMP-101 salary 145000"

    h1 = hash_history([{"role": "user", "content": "Hello"}])
    h2 = hash_history([{"role": "USER", "content": "Hello"}])
    assert h1 is not None and h1 == h2
    assert len(h1) == 64

    assert map_trace_final_status("answered") == "answered"
    assert map_trace_final_status("insufficient_evidence") == "insufficient_evidence"
    assert map_trace_final_status("unverified") == "verification_failed"
    assert map_trace_final_status("out_of_scope") == "out_of_scope"
    assert map_trace_final_status("clarification_needed") == "clarification_needed"

    tr_chunks = extract_retrieved_chunk_traces([
        {"chunk_id": 7, "score": 0.88, "signals": {"dense_score": 0.72, "bm25_score": 4.1, "rrf_score": 0.032, "rerank_score": 0.91}}
    ])
    assert tr_chunks[0]["chunk_id"] == 7
    assert tr_chunks[0]["dense_score"] == 0.72
    assert tr_chunks[0]["lexical_score"] == 4.1
    assert tr_chunks[0]["rrf_score"] == 0.032
    assert tr_chunks[0]["rerank_score"] == 0.91


def test_execute_query_and_stream_emit_complete_traces(h0_db):
    source_ids, emb = _seed_mini_kb(h0_db)
    llm = FakeLLMClient()

    # 1. Answered / unverified RAG query captures full trace + trace_id
    res = execute_query(
        db=h0_db,
        question="How many days of paid annual leave do employees receive?",
        source_ids=[source_ids[0]],
        strategy="dense",
        min_score=-1.0,  # FakeEmbedder hash vectors range in [-1, 1]; keep >= -1 so LLM trace always runs
        embedder=emb,
        llm_client=llm,
    )
    assert "trace_id" in res and res["trace_id"].startswith("tr_")
    tr = h0_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert tr.query_id == res["query_id"]
    assert tr.raw_query == "How many days of paid annual leave do employees receive?"
    assert tr.cache_decision is not None
    assert isinstance(tr.retrieved_chunks, list)
    assert tr.gate_decision in ("pass", "insufficient_evidence")
    assert isinstance(tr.final_prompt_chunk_ids, list)
    assert tr.model_name is not None
    assert tr.final_status in ("answered", "verification_failed", "insufficient_evidence")
    assert tr.pipeline_config_version == "default"

    # 2. Structured query emits trace_id & records structured trace
    from auth.scope import Scope
    res_struct = execute_query(
        db=h0_db,
        question="What is the total salary?",
        source_ids=[source_ids[1]],
        strategy="auto",
        scope=Scope(tenant_id=1),
        embedder=emb,
        llm_client=llm,
    )
    assert "trace_id" in res_struct
    tr_s = h0_db.query(QueryTrace).filter(QueryTrace.trace_id == res_struct["trace_id"]).first()
    assert tr_s is not None
    assert tr_s.route == "structured"
    assert tr_s.final_status == "answered"

    # 3. Streaming emits trace_id on done event
    done_evt = None
    for evt in execute_query_stream(
        db=h0_db,
        question="What is the compliance extension?",
        source_ids=[source_ids[0]],
        strategy="dense",
        min_score=-1.0,  # FakeEmbedder hash vectors range in [-1, 1]; keep >= -1 so LLM trace always runs
        embedder=emb,
        llm_client=llm,
    ):
        if evt["type"] == "done":
            done_evt = evt["result"]
    assert done_evt is not None
    assert done_evt["trace_id"].startswith("tr_")
    assert h0_db.query(QueryTrace).filter(QueryTrace.trace_id == done_evt["trace_id"]).first() is not None


def test_api_endpoints_return_trace_id(h0_db, h0_auth):
    source_ids, emb = _seed_mini_kb(h0_db)

    with patch("routers.rag.query_endpoint", wraps=None):
        resp = client.post(
            "/query",
            json={"question": "How many employees are in staff?", "source_ids": [source_ids[1]], "strategy": "auto"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "trace_id" in body and body["trace_id"].startswith("tr_")

    thread = ChatThread(tenant_id=1, user_id=1, title="H0 Thread", scope_mode="all", source_ids=[])
    h0_db.add(thread)
    h0_db.commit()
    h0_db.refresh(thread)

    greet_resp = client.post(
        f"/workspace-chat/threads/{thread.id}/messages",
        json={"message": "hello!", "stream": False},
    )
    assert greet_resp.status_code == 200
    g_body = greet_resp.json()
    assert g_body["trace_id"].startswith("tr_")
    assert g_body["assistant_message"]["trace_id"] == g_body["trace_id"]


def test_h0_new_metrics_computations():
    cited_chunk = "Employee EMP-101 earns $145,000 per year and has 24 days leave."
    retrieved = [
        {"rank": 1, "chunk_id": 11, "content": cited_chunk, "relevant": True},
        {"rank": 2, "chunk_id": 12, "content": "Unrelated chunk.", "relevant": False},
    ]

    # Grounded answer -> high faithfulness, 0.0 unsupported_number_rate
    assert compute_unsupported_number_rate("EMP-101 earns $145,000 with 24 days leave.", [cited_chunk]) == 0.0
    assert compute_claim_faithfulness("EMP-101 earns $145,000 per year [11].", [cited_chunk], [11]) == 1.0

    # Hallucinated number -> non-zero unsupported_number_rate, 0.0 faithfulness
    unsup = compute_unsupported_number_rate("EMP-101 earns $999,000 per year [11].", [cited_chunk])
    assert unsup == pytest.approx(0.5)
    assert compute_claim_faithfulness("EMP-101 earns $999,000 per year [11].", [cited_chunk], [11]) == 0.0

    # Abstention precision & recall
    m_tp = compute_item_metrics(
        item_type="unanswerable", expected_evidence=[], expected_facts=[], expected_value=None,
        expected_route="semantic", retrieved=[], answer=None, status="insufficient_evidence",
        citations=[], route="semantic", generate=True, predicted_route="semantic",
    )
    assert m_tp["abstention_recall"] == 1.0
    assert m_tp["abstention_precision"] == 1.0

    m_fn = compute_item_metrics(
        item_type="unanswerable", expected_evidence=[], expected_facts=[], expected_value=None,
        expected_route="semantic", retrieved=retrieved, answer="Made up 50 days [11].",
        status="success", citations=[11], route="semantic", generate=True, predicted_route="semantic",
    )
    assert m_fn["abstention_recall"] == 0.0
    assert "abstention_precision" not in m_fn

    m_fp = compute_item_metrics(
        item_type="answerable", expected_evidence=[{"span": cited_chunk}], expected_facts=["145,000"],
        expected_value=None, expected_route="exact", retrieved=retrieved, answer=None,
        status="insufficient_evidence", citations=[], route="exact", generate=True, predicted_route="exact",
        cache_attack_false_hit=1.0,
    )
    assert m_fp["abstention_precision"] == 0.0
    assert m_fp["answer_correctness"] == 0.0
    assert m_fp["cache_false_hit_rate"] == 1.0


def test_hallucination_regression_suite_lint_and_baseline_eval(h0_db):
    emb = FakeEmbedder(dim=384)
    with patch("routers.indexing.get_embedder", return_value=emb):
        seed_info = seed_hallucination_regression_suite(h0_db, tenant_id=1)

    required_categories = {
        "prose_single_fact",
        "record_lookup_id",
        "unanswerable_plausible",
        "out_of_scope",
        "followup_history",
        "multi_part_comparison",
        "cache_attack",
        "adjacent_record",
        "hinglish_hindi",
        "aggregation",
        "prompt_injection",
    }
    assert set(seed_info["category_counts"].keys()) == required_categories
    for cat, count in seed_info["category_counts"].items():
        assert count >= 8, f"Category {cat} has only {count} items"

    assert seed_info["split_counts"] == {"dev": seed_info["item_count"]}
    failing_details = [x for x in seed_info["lint"]["items"] if x.get("lint_failed")]
    assert seed_info["lint"]["lint_failed_count"] == 0, f"Lint failures: {failing_details}"

    run = EvalRun(
        tenant_id=1,
        suite_id=seed_info["suite_id"],
        name="h0_unit_baseline",
        variant={"strategy": "auto", "top_k": 5, "use_rerank": False},
        config_hash="h0_unit_hash",
        generate=False,
        judge=False,
        include_unreviewed=True,
        status="queued",
        seed=42,
    )
    h0_db.add(run)
    h0_db.commit()
    h0_db.refresh(run)

    with patch("indexing.embedder.get_embedder", return_value=emb), patch("retrieval.dense.get_embedder", return_value=emb):
        execute_eval_run(db=h0_db, run_id=run.id)

    rep = generate_run_report(h0_db, run.id, split="all")
    assert rep["n"] == seed_info["item_count"]
    assert "abstention_recall" in rep["metrics"] and not rep["metrics"]["abstention_recall"]["na"]
    assert "cache_false_hit_rate" in rep["metrics"] and not rep["metrics"]["cache_false_hit_rate"]["na"]
    assert "route_accuracy" in rep["metrics"] and not rep["metrics"]["route_accuracy"]["na"]
    assert set(rep["category_slices"].keys()) == required_categories

    md = generate_markdown_scorecard(h0_db, [run.id], split="all")
    assert "abstention_recall" in md
    assert "cache_false_hit_rate" in md
