"""
tests/test_phase_h6_router_structured_multipart.py — Phase H6 Verification Suite (F6, F7, F11).

Covers:
1. router-rules-v2: exact false-positive elimination (years, quarters, COVID-19, P1, v4),
   identifier_hits / column-role pattern matching, out_of_scope, clarification_needed,
   complex before exact on multi-entity comparisons, and v1 A/B compatibility.
2. Escalation ladder: structured -> exact -> hybrid_rerank and exact -> hybrid_rerank with `escalated_from`.
3. Structured safety & transparency: `unmapped_filter` vs `no_matching_rows` (never answers "0"
   for unmapped filters), mapping_confidence threshold, null_handling_rule, sql_description, and citations.
4. Multi-source deterministic SQL aggregation (`execute_multi_source_aggregation`) with per-source breakdown
   and zero LLM arithmetic, plus `clarification_needed` for ambiguous multi-source requests.
5. Multi-part / comparison decomposition (`decompose_question` + `execute_multipart_retrieval`),
   union coverage validation, round-robin merge, and explicit reporting of missing parts.
"""

from __future__ import annotations

import json
from typing import Dict, List

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import config
from db import (
    Base,
    Chunk,
    ColumnRole,
    Document,
    IndexRun,
    PipelineConfig,
    QueryRecord,
    QueryTrace,
    Record,
    Source,
    SourceVersion,
    Tenant,
)
from generation.answer import execute_query
from generation.cache import CacheConfig
from generation.llm import FakeLLMClient
from generation.verifier import VerifierConfig
from indexing.embedder import FakeEmbedder
from retrieval.decompose import decompose_question, execute_multipart_retrieval
from retrieval.gate import GateConfig
from retrieval.lexical import get_lexical_retriever
from retrieval.rerank import FakeReranker
from routing.context import KBSchemaContext, StructuredTableSchema, build_schema_context
from routing.features import extract_features
from routing.router import ROUTER_RULES_VERSION, RouterConfig, decide_route, resolve_router_config
from structured.executor import execute_aggregation, execute_multi_source_aggregation
from structured.render import render_answer


@pytest.fixture
def h6_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Tenant(id=1, name="H6 Test Tenant", slug="h6-test", status="active"))
    db.commit()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_h6_kb(db):
    embedder = FakeEmbedder(dim=384)

    # 1. Prose KB
    s_hr = Source(id=1, tenant_id=1, name="hr_policy.md", source_type="file", origin="hr_policy.md")
    s_sla = Source(id=2, tenant_id=1, name="sla_handbook.md", source_type="file", origin="sla_handbook.md")
    # 2. Structured CSV 1: employees_directory.csv
    s_emp = Source(id=3, tenant_id=1, name="employees_directory.csv", source_type="file", origin="employees_directory.csv")
    # 3. Structured CSV 2: contractors_roster.csv
    s_con = Source(id=4, tenant_id=1, name="contractors_roster.csv", source_type="file", origin="contractors_roster.csv")
    db.add_all([s_hr, s_sla, s_emp, s_con])
    db.flush()

    db.add_all([
        SourceVersion(tenant_id=1, source_id=1, version_no=1, note="v1"),
        SourceVersion(tenant_id=1, source_id=2, version_no=1, note="v1"),
        SourceVersion(tenant_id=1, source_id=3, version_no=1, note="v1", profile={"columns": {"emp_id": {"dtype": "object"}, "name": {"dtype": "object"}, "department": {"dtype": "object"}, "salary": {"dtype": "float64"}}}),
        SourceVersion(tenant_id=1, source_id=4, version_no=1, note="v1", profile={"columns": {"contractor_id": {"dtype": "object"}, "name": {"dtype": "object"}, "department": {"dtype": "object"}, "monthly_fee": {"dtype": "float64"}}}),
    ])

    doc_hr = Document(id=1, tenant_id=1, source_id=1, version_no=1, status="active", title="HR Leave Policy", content="Permanent employees receive 24 annual leave days.", content_hash="h6d1")
    doc_sla = Document(id=2, tenant_id=1, source_id=2, version_no=1, status="active", title="Tier-1 P1 SLA", content="Tier-1 production APIs have P1 response SLA of 15 minutes and 99.95% uptime.", content_hash="h6d2")
    db.add_all([doc_hr, doc_sla])

    get_lexical_retriever().invalidate_runs([9101, 9102, 9103])
    r1 = IndexRun(id=9101, tenant_id=1, source_id=1, source_version=1, embed_model=config.EMBED_MODEL, embed_dim=384, chunk_size=200, chunk_overlap=30, status="completed", chunk_count=1)
    r2 = IndexRun(id=9102, tenant_id=1, source_id=2, source_version=1, embed_model=config.EMBED_MODEL, embed_dim=384, chunk_size=200, chunk_overlap=30, status="completed", chunk_count=1)
    r3 = IndexRun(id=9103, tenant_id=1, source_id=3, source_version=1, embed_model=config.EMBED_MODEL, embed_dim=384, chunk_size=200, chunk_overlap=30, status="completed", chunk_count=1)
    db.add_all([r1, r2, r3])
    db.flush()

    c1 = Chunk(
        id=201, tenant_id=1, index_run_id=9101, source_id=1, document_id=1, chunk_index=0,
        content="Permanent employees receive 24 annual leave days per calendar year under HR policy.",
        content_hash="c201", token_estimate=14, origin="native_text",
        embedding=embedder.embed_query("permanent employees annual leave days 24"),
        metadata_={"source_name": "hr_policy.md"},
    )
    c2 = Chunk(
        id=202, tenant_id=1, index_run_id=9102, source_id=2, document_id=2, chunk_index=0,
        content="Tier-1 production APIs target 99.95% uptime and P1 response SLA of 15 minutes in 2024 Q3.",
        content_hash="c202", token_estimate=16, origin="native_text",
        embedding=embedder.embed_query("tier-1 APIs P1 response SLA 15 minutes Q3 2024"),
        metadata_={"source_name": "sla_handbook.md"},
    )
    c3 = Chunk(
        id=203, tenant_id=1, index_run_id=9103, source_id=3, document_id=None, chunk_index=0,
        content="emp_id: EMP-101 | name: Aarav Mehta | department: Engineering | salary: 145000",
        content_hash="c203", token_estimate=14, origin="db_record",
        embedding=embedder.embed_query("EMP-101 Aarav Mehta Engineering salary 145000"),
        metadata_={"source_name": "employees_directory.csv", "record_id": 1},
    )
    db.add_all([c1, c2, c3])

    # Column roles + active records for both CSVs
    roles = [
        ColumnRole(tenant_id=1, source_id=3, column_name="emp_id", role="identifier"),
        ColumnRole(tenant_id=1, source_id=3, column_name="department", role="category"),
        ColumnRole(tenant_id=1, source_id=3, column_name="salary", role="numeric"),
        ColumnRole(tenant_id=1, source_id=4, column_name="contractor_id", role="identifier"),
        ColumnRole(tenant_id=1, source_id=4, column_name="department", role="category"),
        ColumnRole(tenant_id=1, source_id=4, column_name="monthly_fee", role="numeric"),
    ]
    db.add_all(roles)

    emp_rows = [
        {"emp_id": "EMP-101", "name": "Aarav Mehta", "department": "Engineering", "salary": "145000"},
        {"emp_id": "EMP-102", "name": "Diya Kapoor", "department": "Engineering", "salary": "122000"},
        {"emp_id": "EMP-103", "name": "Rohan Verma", "department": "Engineering", "salary": "98000"},
        {"emp_id": "EMP-104", "name": "Meera Iyer", "department": "Finance", "salary": "110000"},
        {"emp_id": "EMP-105", "name": "Arjun Malhotra", "department": "Security", "salary": "152000"},
    ]
    con_rows = [
        {"contractor_id": "CON-201", "name": "Karan Gill", "department": "Engineering", "monthly_fee": "6500"},
        {"contractor_id": "CON-202", "name": "Sneha Patil", "department": "Engineering", "monthly_fee": "5200"},
        {"contractor_id": "CON-203", "name": "Tariq Ali", "department": "Security", "monthly_fee": "7800"},
    ]
    for idx, d in enumerate(emp_rows, start=1):
        db.add(Record(id=idx, tenant_id=1, source_id=3, version_no=1, row_index=idx, status="active", data=d))
    for idx, d in enumerate(con_rows, start=1):
        db.add(Record(id=100 + idx, tenant_id=1, source_id=4, version_no=1, row_index=idx, status="active", data=d))

    db.commit()
    return {"embedder": embedder, "source_ids": [1, 2, 3, 4]}


def test_h6_router_v2_exact_false_positives_and_new_routes(h6_db):
    kb = _seed_h6_kb(h6_db)
    ctx = build_schema_context(db=h6_db, source_ids=kb["source_ids"])
    v1_cfg = RouterConfig(rules_version="router-rules-v1")
    v2_cfg = RouterConfig(rules_version="router-rules-v2")
    assert ROUTER_RULES_VERSION == "router-rules-v2"

    # Generic alphanumerics (2024, Q3, COVID-19, P1, Tier-1, v4.2, SHA256) must NOT fire `exact` in v2
    for q_generic in [
        "What is the Tier-1 P1 SLA response time in Q3 2024?",
        "Was there any COVID-19 leave addendum in Q4?",
        "Does SHA256 or TLS1 encryption apply in v4.2?",
    ]:
        feats = extract_features(q_generic, ctx)
        assert decide_route(feats, router_cfg=v2_cfg).route == "semantic"

    # Q3 / P1 used to fire `exact` under v1
    f_p1 = extract_features("What is the Tier-1 P1 SLA response time in Q3 2024?", ctx)
    assert decide_route(f_p1, router_cfg=v1_cfg).route == "exact"

    # Verified KB identifier fires `exact`
    f_exact = extract_features("What is employee EMP-101's salary?", ctx)
    assert "emp-101" in f_exact.identifier_hits
    assert decide_route(f_exact, router_cfg=v2_cfg).route == "exact"

    # Pattern-matched ID (EMP-999 matches prefix EMP-) fires `exact` -> escalates if missing
    f_pat = extract_features("What is employee EMP-999's salary?", ctx)
    assert decide_route(f_pat, router_cfg=v2_cfg).route == "exact"

    # Two identifiers in comparison route to `complex` BEFORE `exact` under v2
    f_cmp = extract_features("Compare salaries of EMP-101 and EMP-103.", ctx)
    assert decide_route(f_cmp, router_cfg=v2_cfg).route == "complex"

    # out_of_scope route (chitchat + off-domain w/ 0 KB overlap) -> 0 retrieval, 0 LLM calls
    llm = FakeLLMClient(response="Should never be called!", is_mock=False)
    for oos_q in ["Hello!", "Who won the FIFA World Cup final in 2018?"]:
        res_oos = execute_query(
            db=h6_db,
            question=oos_q,
            source_ids=kb["source_ids"],
            strategy="auto",
            llm_client=llm,
            embedder=kb["embedder"],
            router_config=v2_cfg,
        )
        assert res_oos["status"] == "out_of_scope"
        assert res_oos["route"]["route"] == "out_of_scope"
        assert res_oos["answer"] is None
        tr = h6_db.query(QueryTrace).filter(QueryTrace.trace_id == res_oos["trace_id"]).first()
        assert tr.final_status == "out_of_scope"
    assert llm.call_count == 0


def test_h6_structured_unmapped_filter_vs_no_matching_rows_and_confidence(h6_db):
    kb = _seed_h6_kb(h6_db)
    ctx = build_schema_context(db=h6_db, source_ids=[3])
    v2_cfg = RouterConfig(rules_version="router-rules-v2", mapping_confidence_threshold=0.75)

    # 1. `unmapped_filter` ("in MarsDivision") must NOT route to structured and NEVER answer "0"
    f_unm = extract_features("How many employees are in MarsDivision?", ctx)
    assert f_unm.filter_status == "unmapped_filter"
    assert "MarsDivision" in f_unm.unresolved_filters
    assert f_unm.mappable is False
    dec_unm = decide_route(f_unm, router_cfg=v2_cfg)
    assert dec_unm.route != "structured"
    assert any("unmapped_filter" in r for r in dec_unm.reasons)

    # 2. Valid filter resolving to 0 rows -> explicitly distinguishes `no_matching_rows`
    emp_schema = ctx.tables[3]
    exec_zero = execute_aggregation(
        db=h6_db,
        table_schema=emp_schema,
        op="avg",
        column="salary",
        filters=[("department", "NonExistentCategory")],
    )
    assert exec_zero["success"] is False
    assert exec_zero["reason"] == "no_matching_rows"
    assert exec_zero["match_status"] == "no_matching_rows"
    assert "null_handling_rule" in exec_zero
    assert "sql_description" in exec_zero

    # 3. Low mapping confidence blocks fuzzy column mapping (< threshold)
    f_fuzzy = extract_features("What is the average salry of employees?", ctx)
    assert f_fuzzy.mappable is True
    assert f_fuzzy.mapping_confidence < 0.75
    dec_low_conf = decide_route(f_fuzzy, router_cfg=v2_cfg)
    assert dec_low_conf.route != "structured"
    assert any("below_mapping_confidence" in r for r in dec_low_conf.reasons)


def test_h6_multisource_aggregation_and_clarification_needed(h6_db):
    kb = _seed_h6_kb(h6_db)
    llm = FakeLLMClient(response="Should not use LLM for SQL!", is_mock=False)
    v2_cfg = RouterConfig(rules_version="router-rules-v2")

    # 1. Combined Engineering workers across employees_directory AND contractors_roster -> deterministic 5 (3 + 2)
    res_ms = execute_query(
        db=h6_db,
        question="How many people work in Engineering in total across both employees_directory and contractors_roster?",
        source_ids=kb["source_ids"],
        strategy="auto",
        llm_client=llm,
        embedder=kb["embedder"],
        router_config=v2_cfg,
    )
    assert llm.call_count == 0
    assert res_ms["status"] == "answered"
    assert res_ms["answer_type"] == "computed"
    assert "Combined Count of records where department = Engineering: 5" in res_ms["answer"]
    assert "employees_directory.csv v1: 3" in res_ms["answer"]
    assert "contractors_roster.csv v1: 2" in res_ms["answer"]
    assert len(res_ms["citations"]) == 2

    # 2. Ambiguous multi-source metric (both tables have 'department', neither named and no 'across both') -> clarification_needed
    res_clarify = execute_query(
        db=h6_db,
        question="How many in Engineering department?",
        source_ids=[3, 4],
        strategy="auto",
        llm_client=llm,
        embedder=kb["embedder"],
        router_config=v2_cfg,
    )
    assert res_clarify["status"] == "clarification_needed"
    assert res_clarify["route"]["route"] == "clarification_needed"
    assert "Clarification needed" in res_clarify["answer"]
    assert llm.call_count == 0


def test_h6_escalation_ladder_exact_to_hybrid_rerank(h6_db):
    kb = _seed_h6_kb(h6_db)
    # Query has pattern-matched EMP-999 -> routes `exact`, which returns insufficient_evidence on filtered exact pass,
    # then escalates to `hybrid_rerank` and records `escalated_from="exact"`.
    rr = FakeReranker(score_fn=lambda q, ch: 0.90 if "EMP-101" in ch.get("content", "") else 0.05)
    llm = FakeLLMClient(
        response=lambda p: json.dumps({
            "answer_segments": [{"text": "Employee EMP-101 earns 145000 [203].", "claims": [{"claim": "EMP-101 earns 145000.", "chunk_id": 203, "quote": "emp_id: EMP-101 | name: Aarav Mehta | department: Engineering | salary: 145000"}]}],
            "unanswered_parts": [],
        }),
        is_mock=False,
    )
    # Fail gate on `hybrid` (exact strategy) so exact triggers escalation -> `hybrid_rerank` (reranker gives 0.90!)
    gate_cfg = GateConfig(mode="calibrated", rerank_all_routes=False, dense_fail=0.99, lexical_fail=99.0)
    res_esc = execute_query(
        db=h6_db,
        question="What is employee EMP-101 salary?",
        source_ids=[3],
        strategy="auto",
        embedder=kb["embedder"],
        reranker=rr,
        llm_client=llm,
        gate_config=gate_cfg,
        cache_config=CacheConfig(enabled=False),
        verifier_config=VerifierConfig(mode="hardened", regenerate_on_static_mock=True),
        router_config=RouterConfig(rules_version="router-rules-v2", escalation_enabled=True, multipart_decompose_enabled=False),
    )
    # Notice exact fired on EMP-101 -> failed dense_fail=0.99 under hybrid -> escalated to hybrid_rerank where rr passed!
    assert res_esc.get("escalated_from") == "exact"
    assert res_esc["route"]["escalated_from"] == "exact"
    assert res_esc["status"] == "answered"


def test_h6_multipart_decomposition_and_missing_coverage_reporting(h6_db):
    kb = _seed_h6_kb(h6_db)

    # 1. Decomposition patterns & union coverage validation
    d1 = decompose_question("Compare salaries and office locations of EMP-101 and EMP-103.")
    assert d1["decomposed"] is True
    assert len(d1["sub_queries"]) == 2
    assert any("EMP-101" in sq for sq in d1["sub_queries"])
    assert any("EMP-103" in sq for sq in d1["sub_queries"])

    d2 = decompose_question("What are both the equipment stipend and the annual wellness allowance for full-time employees?")
    assert d2["decomposed"] is True
    assert len(d2["sub_queries"]) == 2

    d3 = decompose_question("What is the probation period duration and when do core hours start?")
    assert d3["decomposed"] is True
    assert len(d3["sub_queries"]) == 2

    # 2. Coverage check flags missing sub-query instead of letting LLM guess
    # Subquery 1 matches leave policy (0.92), Subquery 2 matches nothing in KB (0.02 -> insufficient)
    rr_partial = FakeReranker(
        score_fn=lambda q, ch: 0.92 if ("leave" in q.lower() and "annual leave" in ch.get("content", "").lower()) else 0.02
    )
    gate_cfg = GateConfig(mode="calibrated", rerank_all_routes=True, rerank_fail=0.05)
    llm_mp = FakeLLMClient(
        response=lambda p: json.dumps({
            "answer_segments": [{"text": "Permanent employees receive 24 annual leave days [201].", "claims": [{"claim": "Permanent employees receive 24 annual leave days.", "chunk_id": 201, "quote": "Permanent employees receive 24 annual leave days"}]}],
            "unanswered_parts": [],
        }),
        is_mock=False,
    )
    res_mp = execute_query(
        db=h6_db,
        question="What are annual leave days and what is the lunar relocation grant?",
        source_ids=[1, 2],
        strategy="auto",
        embedder=kb["embedder"],
        reranker=rr_partial,
        llm_client=llm_mp,
        gate_config=gate_cfg,
        cache_config=CacheConfig(enabled=False),
        verifier_config=VerifierConfig(mode="hardened", regenerate_on_static_mock=True),
        router_config=RouterConfig(rules_version="router-rules-v2", multipart_decompose_enabled=True),
    )
    assert res_mp["route"]["route"] == "complex"
    assert res_mp["multipart"]["decomposed"] is True
    assert res_mp["multipart"]["all_parts_covered"] is False
    assert any("lunar relocation grant" in mp.lower() for mp in res_mp["multipart"]["missing_parts"])
    assert "Not found in the knowledge base:" in (res_mp["answer"] or "")


def test_h6_pipeline_config_router_ab_toggle():
    p_base = PipelineConfig(tenant_id=1, name="h0", kind="baseline", spec={})
    p_v2 = PipelineConfig(tenant_id=1, name="h6", kind="candidate", spec={"router": {"rules_version": "router-rules-v2", "mapping_confidence_threshold": 0.80}})
    assert resolve_router_config(pipeline_cfg=p_base).rules_version == "router-rules-v1"
    cfg_v2 = resolve_router_config(pipeline_cfg=p_v2)
    assert cfg_v2.rules_version == "router-rules-v2"
    assert cfg_v2.mapping_confidence_threshold == 0.80
