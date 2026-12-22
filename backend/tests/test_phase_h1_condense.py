"""
tests/test_phase_h1_condense.py — Verification tests for Phase H1 Conversation-Aware Query Condensation (F1):

Covers:
1. Pre-check skipping LLM call on empty history or standalone/topic-switch queries.
2. Follow-up set & pronoun set condensation with mock condenser LLM.
3. Topic-switch isolation: history entity must NOT leak into an unrelated new question.
4. Hinglish follow-up & Hindi Devanagari script preservation.
5. Validator rejecting invented IDs/numbers, dropped original tokens/quotes, or lost script, falling back strictly to original query.
6. Explicit structured entity carry-over (`EMP-101`, `department=Engineering`) into extract_features and execute_aggregation.
7. PipelineConfig A/B switch (`condense.enabled=False` vs `True`, `max_history_turns`).
8. E2E `execute_query` & `execute_query_stream`: router, cache key, retrieval use condensed query; QueryTrace logs both `raw_query` and `condensed_query`; `QueryRecord.question` stores original only.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth.scope import Scope
from db import (
    Base,
    ColumnRole,
    Document,
    PipelineConfig,
    QueryRecord,
    QueryTrace,
    Record,
    SemanticCacheEntry,
    Source,
    SourceVersion,
    Tenant,
)
from generation.answer import execute_query, execute_query_stream
from generation.condense import (
    CondenseConfig,
    condense_query,
    extract_history_entity_carryover,
    needs_condensation,
    resolve_condense_config,
    validate_condensed_query,
)
from generation.llm import FakeLLMClient
from indexing.embedder import FakeEmbedder
from routers.indexing import perform_indexing
from routing.context import build_schema_context
from routing.features import extract_features
from routing.router import decide_route
from unittest.mock import patch


@pytest.fixture
def h1_db():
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
    yield db
    db.close()


def _seed_h1_kb(db):
    emb = FakeEmbedder(dim=384)
    doc_text = (
        "Full-time permanent employees receive 24 days of paid annual leave.\n\n"
        "Sick leave requires a medical certificate when exceeding 3 consecutive workdays.\n\n"
        "Newly hired engineers complete a 6-month probation period."
    )
    src_doc = Source(tenant_id=1, name="hr_h1.md", source_type="file")
    db.add(src_doc)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=src_doc.id, version_no=1, note="h1", profile={}))
    db.add(Document(tenant_id=1, source_id=src_doc.id, modality="text", title="HR H1", page_number=1, content=doc_text, word_count=len(doc_text.split()), version_no=1, status="active", metadata_={"document_title": "HR H1"}))

    src_emp = Source(tenant_id=1, name="employees_h1.csv", source_type="file")
    db.add(src_emp)
    db.flush()
    profile = {
        "columns": {
            "emp_id": {"role": "identifier", "distinct_count": 3, "sample_values": ["EMP-101", "EMP-102", "EMP-104"]},
            "department": {"role": "category", "distinct_count": 2, "sample_values": ["Engineering", "Finance"]},
            "salary": {"role": "numeric", "distinct_count": 3, "sample_values": ["145000", "122000", "135000"]},
            "manager": {"role": "entity", "distinct_count": 2, "sample_values": ["Priya Nair", "Vikram Shah"]},
        }
    }
    db.add(SourceVersion(tenant_id=1, source_id=src_emp.id, version_no=1, note="h1", profile=profile))
    rows = [
        {"emp_id": "EMP-101", "department": "Engineering", "salary": "145000", "manager": "Priya Nair"},
        {"emp_id": "EMP-102", "department": "Engineering", "salary": "122000", "manager": "Priya Nair"},
        {"emp_id": "EMP-104", "department": "Finance", "salary": "135000", "manager": "Vikram Shah"},
    ]
    for i, r in enumerate(rows, start=1):
        db.add(Record(tenant_id=1, source_id=src_emp.id, version_no=1, row_index=i, data=r, status="active"))
    for col, role in [("emp_id", "identifier"), ("department", "category"), ("salary", "numeric"), ("manager", "entity")]:
        db.add(ColumnRole(tenant_id=1, source_id=src_emp.id, column_name=col, role=role, confirmed=True))
    db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        perform_indexing(db=db, source_id=src_doc.id, chunk_size=120, chunk_overlap=0)
        perform_indexing(db=db, source_id=src_emp.id, chunk_size=120, chunk_overlap=0)

    return [src_doc.id, src_emp.id], emb


def test_precheck_skips_no_history_and_topic_switches():
    # Empty history -> skipped
    assert needs_condensation("And what is his salary?", None)[0] is False
    assert needs_condensation("And what is his salary?", [])[0] is False

    history = [
        {"role": "user", "content": "Tell me about employee EMP-101 in Engineering."},
        {"role": "assistant", "content": "EMP-101 earns 145000 and reports to Priya Nair."},
    ]
    # Unrelated topic switches must NOT trigger condensation (0 LLM calls)
    assert needs_condensation("What is the probation period for newly hired engineers?", history) == (False, "standalone_query")
    assert needs_condensation("What is the annual salary of EMP-102?", history) == (False, "standalone_query")
    assert needs_condensation("hello!", history)[0] is False

    mock_llm = FakeLLMClient(response=lambda p: "Should NOT be called")
    res = condense_query("What is the probation period for newly hired engineers?", history, llm_client=mock_llm)
    assert mock_llm.call_count == 0
    assert res.did_condense is False
    assert res.standalone_query == "What is the probation period for newly hired engineers?"
    assert res.carried_identifiers == []
    assert res.carried_filters == []

    # Follow-ups and pronouns MUST trigger
    assert needs_condensation("And what is his annual salary?", history)[0] is True
    assert needs_condensation("Uski monthly fee kitni hai?", history)[0] is True
    assert needs_condensation("Are contractors eligible for that stipend?", history)[0] is True
    assert needs_condensation("Duration?", history)[0] is True


def test_validator_rejects_invented_ids_numbers_dropped_quotes_and_script_loss():
    history = [{"role": "user", "content": "Tell me about EMP-101 in Engineering."}]

    # Reject invented ID EMP-999 not in original or history
    ok, reason = validate_condensed_query("And what is his salary?", history, "What is employee EMP-999 salary?")
    assert ok is False and "invented" in reason

    # Reject invented number 2029 not in original or history
    ok2, reason2 = validate_condensed_query("And what is his salary?", history, "What is EMP-101 salary in 2029?")
    assert ok2 is False and "invented_tokens" in reason2

    # Reject dropped original quoted string or number
    ok3, reason3 = validate_condensed_query('What is his "total compensation" for 2024?', history, "What is EMP-101 salary in 2024?")
    assert ok3 is False and "dropped_quoted_string" in reason3

    # Reject lost Devanagari script
    ok4, reason4 = validate_condensed_query("उसका वेतन कितना है?", [{"role": "user", "content": "EMP-101 के बारे में बताएं"}], "What is EMP-101 salary?")
    assert ok4 is False and "script_mismatch" in reason4

    # Fallback on rejection preserves original query verbatim
    bad_llm = FakeLLMClient(response=lambda p: "What is employee EMP-999 salary?")
    res = condense_query("And what is his salary?", history, llm_client=bad_llm)
    assert res.validator_passed is False
    assert res.did_condense is False
    assert res.standalone_query == "And what is his salary?"


def test_hinglish_followup_and_entity_carryover_for_structured_route(h1_db):
    source_ids, _ = _seed_h1_kb(h1_db)
    ctx = build_schema_context(db=h1_db, source_ids=source_ids)

    # 1. Hinglish follow-up carrying identifier CON/EMP deterministically
    hing_hist = [{"role": "user", "content": "Employee EMP-102 Diya Kapoor kis department me hai?"}]
    hing_llm = FakeLLMClient(response=lambda p: "Employee EMP-102 ki salary aur manager kaun hai?")
    res_hing = condense_query(
        "Uski salary aur manager kaun hai?",
        hing_hist,
        llm_client=hing_llm,
        schema_context=ctx,
    )
    assert res_hing.did_condense is True
    assert res_hing.validator_passed is True
    assert "EMP-102" in res_hing.standalone_query
    assert "EMP-102" in res_hing.carried_identifiers

    # 2. Structured entity filter carry-over (Engineering -> "What is their average salary?")
    struct_hist = [{"role": "user", "content": "List the workers in Engineering"}]
    c_ids, c_filters = extract_history_entity_carryover("What is their average salary?", struct_hist, context=ctx)
    assert any(f.column == "department" and f.value == "Engineering" for f in c_filters)

    feats = extract_features("What is their average salary?", ctx, carried_entity_filters=c_filters, carried_identifiers=c_ids)
    dec = decide_route(feats)
    assert dec.route == "structured"
    assert any(f.column == "department" and f.value == "Engineering" for f in feats.filter_values)


def test_pipeline_config_switch_and_max_history_turns():
    p_cfg_off = PipelineConfig(tenant_id=1, name="h0", kind="baseline", source_ids=[1], spec={"router_enabled": True}, spec_hash="h0")
    assert resolve_condense_config(pipeline_cfg=p_cfg_off).enabled is False

    p_cfg_on = PipelineConfig(
        tenant_id=1,
        name="h1",
        kind="recommended",
        source_ids=[1],
        spec={"condense": {"enabled": True, "model": "gemini-2.0-flash", "max_history_turns": 2}},
        spec_hash="h1",
    )
    cfg = resolve_condense_config(pipeline_cfg=p_cfg_on)
    assert cfg.enabled is True
    assert cfg.model == "gemini-2.0-flash"
    assert cfg.max_history_turns == 2


def test_e2e_condense_flows_into_router_cache_retrieval_and_trace(h1_db):
    source_ids, emb = _seed_h1_kb(h1_db)
    scope = Scope(tenant_id=1)

    # Condenser rewrites follow-up into standalone query containing EMP-101
    cond_llm = FakeLLMClient(response=lambda p: "What is the annual salary of employee EMP-101?")
    ans_llm = FakeLLMClient(response=lambda p: "Employee EMP-101 has an annual salary of 145000 [1].")
    history = [
        {"role": "user", "content": "Tell me about employee EMP-101."},
        {"role": "assistant", "content": "Aarav Mehta (EMP-101) is in Engineering."},
    ]

    # Seed semantic cache under the condensed query key so we verify cache uses condensed query!
    q_vec = emb.embed_query("What is the annual salary of employee EMP-101?")
    scope_key = ",".join(str(s) for s in sorted(source_ids))
    # Active index version key for source_ids
    from generation.answer import _active_index_version_key
    idx_key = _active_index_version_key(h1_db, source_ids)
    h1_db.add(SemanticCacheEntry(
        tenant_id=1,
        scope_key=scope_key,
        index_version_key=idx_key,
        question="What is the annual salary of employee EMP-101?",
        question_embedding=q_vec,
        answer="Cached: EMP-101 earns 145000 [1].",
        citations=[],
        route="exact",
        answer_type="generated",
    ))
    h1_db.commit()

    # 1. Execute follow-up -> router + cache use condensed query -> cache hits with legacy exact-route mode
    from generation.cache import CacheConfig
    res = execute_query(
        db=h1_db,
        question="And what is his annual salary?",
        source_ids=source_ids,
        strategy="auto",
        scope=scope,
        history=history,
        llm_client=ans_llm,
        condense_llm_client=cond_llm,
        embedder=emb,
        cache_config=CacheConfig(mode="legacy", bypass_exact_route=False, bypass_identifier_queries=False),
    )
    assert res["answer"] == "Cached: EMP-101 earns 145000 [1]."
    tr = h1_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert tr.raw_query == "And what is his annual salary?"
    assert tr.condensed_query == "What is the annual salary of employee EMP-101?"
    assert tr.route == "exact"  # router saw condensed query containing EMP-101
    assert tr.cache_decision["hit"] is True
    assert tr.history_hash is not None
    qr = h1_db.query(QueryRecord).filter(QueryRecord.id == res["query_id"]).first()
    assert qr.question == "And what is his annual salary?"  # UI/API keeps raw question only

    # 2. Structured carry-over E2E (Engineering -> "What is their average salary?")
    res_struct = execute_query(
        db=h1_db,
        question="What is their average salary?",
        source_ids=[source_ids[1]],
        strategy="auto",
        scope=scope,
        history=[{"role": "user", "content": "Show employees in Engineering"}],
        llm_client=ans_llm,
        condense_llm_client=FakeLLMClient(response=lambda p: "What is the average salary for department Engineering?"),
        embedder=emb,
    )
    assert res_struct["status"] == "answered"
    assert res_struct["answer_type"] == "computed"
    # Average of Engineering (145000 + 122000) / 2 = 133500
    assert "133,500" in res_struct["answer"] or "133500" in res_struct["answer"]

    # 3. Streaming trace logs condensed_query too
    done_ev = None
    for ev in execute_query_stream(
        db=h1_db,
        question="And what is his salary?",
        source_ids=source_ids,
        strategy="auto",
        scope=scope,
        history=history,
        llm_client=ans_llm,
        condense_llm_client=cond_llm,
        embedder=emb,
    ):
        if ev["type"] == "done":
            done_ev = ev["result"]
    assert done_ev is not None
    tr_stream = h1_db.query(QueryTrace).filter(QueryTrace.trace_id == done_ev["trace_id"]).first()
    assert tr_stream.raw_query == "And what is his salary?"
    assert tr_stream.condensed_query == "What is the annual salary of employee EMP-101?"
