"""
Tests for local chat & structured/overview/error fixes:
1. Gemini daily quota (429 PerDay) fast-fails without sleeping; transient 503 retries.
2. Trace status maps llm_error/provider_error -> provider_error and emits error_detail.
3. Workspace overview queries ("main takeaways", "what does this tables tries to explain me",
   "Summarize the main topics across my uploaded documents") return grounded metadata summaries.
4. Structured row listing ("which all departments are there>", "give me short detail about department")
   and deterministic follow-up table carryover ("which are they?" after "how many departments are there?")
   return grounded active records with 0 LLM calls.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db import (
    Base,
    Chunk,
    ColumnRole,
    Document,
    IndexRun,
    QueryTrace,
    Record,
    SemanticColumn,
    SemanticTable,
    Source,
    SourceVersion,
    Tenant,
)
from generation.answer import execute_query
from generation.llm import FakeLLMClient, GeminiLLMClient, LLMError
from indexing.embedder import FakeEmbedder
from generation.traces import TRACE_FINAL_STATUSES, map_trace_final_status
from retrieval.gate import compute_query_term_coverage
from routing.context import build_schema_context
from routing.features import extract_features


@pytest.fixture
def school_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()

    tenant = Tenant(id=1, name="TestTenant", slug="test-tenant")
    db.add(tenant)
    db.flush()

    # 1. Structured table: db: public.departments (5 rows)
    src_dept = Source(id=11, tenant_id=1, source_type="postgres_table", name="db: public.departments")
    db.add(src_dept)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=11, version_no=1))
    tbl_dept = SemanticTable(
        tenant_id=1,
        source_id=11,
        table_name="public.departments",
        description="Departments table",
    )
    db.add(tbl_dept)
    db.flush()
    for cname, role, dtype in [
        ("department_id", "identifier", "text"),
        ("department_name", "category", "text"),
        ("building", "category", "text"),
        ("annual_budget", "numeric", "number"),
    ]:
        db.add(ColumnRole(tenant_id=1, source_id=11, column_name=cname, role=role))
        db.add(SemanticColumn(table_id=tbl_dept.id, tenant_id=1, column_name=cname, data_type=dtype))

    dept_names = [
        ("D-01", "Computer Science", "Turing Hall", 500000),
        ("D-02", "Mathematics", "Euler Wing", 320000),
        ("D-03", "Physics", "Bohr Lab", 410000),
        ("D-04", "Chemistry", "Curie Block", 390000),
        ("D-05", "Biology", "Mendel Center", 370000),
    ]
    for idx, (did, dname, bldg, budget) in enumerate(dept_names):
        db.add(
            Record(
                tenant_id=1,
                source_id=11,
                version_no=1,
                row_index=idx,
                status="active",
                data={
                    "department_id": did,
                    "department_name": dname,
                    "building": bldg,
                    "annual_budget": budget,
                },
            )
        )

    # 2. Second structured table: db: public.courses
    src_course = Source(id=12, tenant_id=1, source_type="postgres_table", name="db: public.courses")
    db.add(src_course)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=12, version_no=1))
    tbl_course = SemanticTable(
        tenant_id=1,
        source_id=12,
        table_name="public.courses",
        description="Courses table",
    )
    db.add(tbl_course)
    db.flush()
    for cname, role, dtype in [
        ("course_code", "identifier", "text"),
        ("course_title", "category", "text"),
        ("credits", "numeric", "number"),
    ]:
        db.add(ColumnRole(tenant_id=1, source_id=12, column_name=cname, role=role))
        db.add(SemanticColumn(table_id=tbl_course.id, tenant_id=1, column_name=cname, data_type=dtype))
    db.add(
        Record(
            tenant_id=1,
            source_id=12,
            version_no=1,
            row_index=0,
            status="active",
            data={"course_code": "CS101", "course_title": "Intro to CS", "credits": 4},
        )
    )

    # 3. Document source: campus_handbook.pdf
    src_doc = Source(id=13, tenant_id=1, source_type="upload", name="campus_handbook.pdf")
    db.add(src_doc)
    db.flush()
    doc = Document(id=1, tenant_id=1, source_id=13, title="Campus Handbook")
    db.add(doc)
    db.flush()
    ir = IndexRun(
        id=1,
        source_id=13,
        source_version=1,
        embed_model="test",
        embed_dim=384,
        chunk_size=500,
        chunk_overlap=50,
        status="completed",
        chunk_count=1,
    )
    db.add(ir)
    db.flush()
    doc_emb = FakeEmbedder(dim=384).embed_query("What are library borrowing rules?")
    db.add(
        Chunk(
            index_run_id=1,
            source_id=13,
            document_id=1,
            chunk_index=0,
            content="Academic policies cover grading, attendance, and library borrowing rules and privileges.",
            content_hash="handbook_h1",
            token_estimate=10,
            embedding=doc_emb,
            metadata_={"source_name": "campus_handbook.pdf"},
        )
    )
    db.commit()
    try:
        yield db
    finally:
        db.close()


def test_gemini_daily_quota_fast_fails_without_sleeping():
    client = GeminiLLMClient(api_key="dummy-test-key", max_retries=4, initial_backoff=1.0)
    mock_genai = MagicMock()
    mock_genai.models.generate_content.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier exceeded; retryDelay: 42000s"
    )
    client._client = mock_genai

    with patch("generation.llm.time.sleep") as mock_sleep:
        with pytest.raises(LLMError):
            client.generate("hello")
        assert mock_sleep.call_count == 0
        assert mock_genai.models.generate_content.call_count == 1


def test_gemini_transient_error_still_retries():
    client = GeminiLLMClient(api_key="dummy-test-key", max_retries=2, initial_backoff=0.1)
    mock_genai = MagicMock()
    ok_resp = SimpleNamespace(text="ok", usage_metadata=None)
    mock_genai.models.generate_content.side_effect = [
        RuntimeError("503 Service Unavailable"),
        ok_resp,
    ]
    client._client = mock_genai

    with patch("generation.llm.time.sleep") as mock_sleep:
        out = client.generate("hello")
        assert out == "ok"
        assert mock_sleep.call_count == 1


def test_trace_status_maps_llm_error_to_provider_error():
    assert "provider_error" in TRACE_FINAL_STATUSES
    assert map_trace_final_status("llm_error") == "provider_error"
    assert map_trace_final_status("provider_error") == "provider_error"
    assert map_trace_final_status("errored") == "provider_error"
    assert map_trace_final_status("unverified") == "verification_failed"


def test_execute_query_llm_429_emits_provider_error_trace_and_detail(school_db):
    from retrieval.gate import GateConfig

    class _QuotaFailLLM(FakeLLMClient):
        def generate(self, prompt: str) -> str:
            raise LLMError("429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier")

    res = execute_query(
        db=school_db,
        question="What are library borrowing rules?",
        source_ids=[13],
        strategy="dense",
        min_score=0.0,
        llm_client=_QuotaFailLLM(),
        embedder=FakeEmbedder(dim=384),
        gate_config=GateConfig(mode="legacy"),
    )
    assert res["status"] == "llm_error"
    assert res["answer"] is None
    assert "429" in (res.get("error_detail") or "")
    tr = school_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert tr.final_status == "provider_error"


def test_gate_stopwords_and_overview_scope_safety(school_db):
    cov, matched, missing = compute_query_term_coverage(
        "Summarize the annual leave policy",
        [{"content": "Annual leave policy allows 24 days off per year."}],
    )
    assert cov == 1.0
    assert "summarize" not in matched and "summarize" not in missing

    ctx = build_schema_context(school_db, source_ids=[11, 12, 13])
    # Specific topic summarize must NOT route to workspace overview
    f_specific = extract_features("Summarize the annual leave policy", ctx)
    assert f_specific.aggregation_intent is None or f_specific.aggregation_intent.op != "overview"


@pytest.mark.parametrize(
    "question,expected_substrs",
    [
        ("What are the main takeaways from my files?", ["public.departments", "public.courses", "campus_handbook.pdf"]),
        ("what does this tables tries to explain me", ["public.departments", "department_name", "5 active rows"]),
        ("Summarize the main topics across my uploaded documents", ["Workspace overview", "campus_handbook.pdf", "public.departments"]),
    ],
)
def test_workspace_overview_queries_work_without_llm(school_db, question, expected_substrs):
    res = execute_query(
        db=school_db,
        question=question,
        source_ids=[11, 12, 13],
        strategy="auto",
        llm_client=FakeLLMClient(always_fail=True),
        embedder=FakeEmbedder(dim=384),
    )
    assert res["status"] == "answered"
    assert res["answer_type"] == "computed"
    for s in expected_substrs:
        assert s in res["answer"]
    assert len(res["citations"]) == 3


@pytest.mark.parametrize(
    "question",
    [
        "which all departments are there>",
        "give me short detail about department",
    ],
)
def test_structured_list_department_queries_without_llm(school_db, question):
    res = execute_query(
        db=school_db,
        question=question,
        source_ids=[11, 12, 13],
        strategy="auto",
        llm_client=FakeLLMClient(always_fail=True),
        embedder=FakeEmbedder(dim=384),
    )
    assert res["status"] == "answered"
    assert res["answer_type"] == "computed"
    assert "Computer Science" in res["answer"]
    assert "Mathematics" in res["answer"]


def test_followup_which_are_they_carries_over_departments_table(school_db):
    history = [
        {"role": "user", "content": "how many departments are there?"},
        {"role": "assistant", "content": "Count of records: 5 (computed from 5 active rows of db: public.departments v1)"},
    ]
    res = execute_query(
        db=school_db,
        question="which are they?",
        source_ids=[11, 12, 13],
        strategy="auto",
        history=history,
        llm_client=FakeLLMClient(always_fail=True),
        embedder=FakeEmbedder(dim=384),
    )
    assert res["status"] == "answered"
    assert res["answer_type"] == "computed"
    assert "Computer Science" in res["answer"]
    tr = school_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert "departments" in (tr.condensed_query or "").lower()


def test_unmapped_superlative_row_identity_still_refused(school_db):
    res = execute_query(
        db=school_db,
        question="Who has the highest bonus?",
        source_ids=[11, 12],
        strategy="auto",
        llm_client=FakeLLMClient(always_fail=True),
        embedder=FakeEmbedder(dim=384),
    )
    assert res["status"] == "insufficient_evidence"
    assert res["reason"] == "row_identity_not_supported"


def test_verifier_handles_ellipsis_quotes_plural_entities_and_grouped_citations():
    from generation.verifier import (
        parse_structured_answer,
        render_structured_answer,
        verify_entities_and_numbers,
        verify_generated_answer,
        verify_quote_in_chunk,
    )

    chunk_3463 = {
        "chunk_id": 3463,
        "content": (
            "To, Mr. Raj Gohel Shree Swaminarayan College of Computer Science Sardarnagar, "
            "Bhavnagar Contact No. : +91 9016655814 Dear Raj, We are pleased to inform you that "
            "you have been selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd."
        ),
    }
    chunk_3465 = {
        "chunk_id": 3465,
        "content": (
            "To, Mr. Rudra Patel Shree Swaminarayan College of Computer Science "
            "selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd. "
            "Devkumar Rathod (Supervisor)"
        ),
    }

    ok_q, reason_q = verify_quote_in_chunk(
        "To, Mr. Raj Gohel ... selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd.",
        chunk_3463,
    )
    assert ok_q is True
    assert reason_q == "quote_ellipsis_ordered_substrings"

    bad_q, _ = verify_quote_in_chunk(
        "To, Mr. Raj Gohel ... completely fabricated sentence here",
        chunk_3463,
    )
    assert bad_q is False

    bad_order_q, _ = verify_quote_in_chunk(
        "selected as an Flutter Internship ... To, Mr. Raj Gohel",
        chunk_3463,
    )
    assert bad_order_q is False

    ok_ent, missing_ent = verify_entities_and_numbers(
        "Selected students include Raj Gohel and Rudra Patel for Flutter Internships.",
        [chunk_3463, chunk_3465],
    )
    assert ok_ent is True, f"unexpected missing entities: {missing_ent}"

    raw_json = """```json
{
  "answer_segments": [
    {
      "text": "Mr. Raj Gohel and Mr. Rudra Patel were selected for Flutter Internships at DreamDrift Designs Pvt. Ltd. [3463, 3465].",
      "claims": [
        {
          "claim": "Mr. Raj Gohel was selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd.",
          "chunk_id": 3463,
          "quote": "To, Mr. Raj Gohel ... selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd."
        },
        {
          "claim": "Mr. Rudra Patel was selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd.",
          "chunk_id": 3465,
          "quote": "To, Mr. Rudra Patel ... selected as an Flutter Internship at DreamDrift Designs Pvt. Ltd."
        }
      ]
    }
  ],
  "unanswered_parts": []
}
```"""
    parsed = parse_structured_answer(raw_json)
    rendered = render_structured_answer(parsed, valid_chunk_ids={3463, 3465})
    assert "[3463][3465]" not in rendered

    v_res = verify_generated_answer(
        question="what is written in this pdf",
        raw_output=raw_json,
        primary_chunks=[chunk_3463, chunk_3465],
        gate_decision="weak_evidence",
    )
    assert v_res["passed"] is True, f"expected pass, got {v_res}"
    assert len(v_res["verified_segments"]) == 1


def test_verifier_allows_pronouns_resume_words_and_clean_failsafe():
    from generation.verifier import build_fail_safe_answer, verify_entities_and_numbers

    chunk_resume = {
        "chunk_id": 3471,
        "content": (
            "Programming Languages: Python, C, C++, Java, PHP, SQL "
            "Web Technologies: MERN Stack, Next.js, FastAPI, TypeScript, Tailwind CSS"
        ),
    }
    ok, missing = verify_entities_and_numbers(
        "His technical skills include Python, FastAPI, and Next.js.",
        [chunk_resume],
    )
    assert ok is True, f"unexpected missing entities: {missing}"

    partial, abstained = build_fail_safe_answer(
        verified_segments=[
            {
                "text": "Ragify is built with Python and FastAPI [3472].",
                "claims": [{"claim": "Ragify uses Python", "chunk_id": 3472, "quote": "Python"}],
            }
        ],
        unanswered_parts=[],
        failed_claims=[{"claim": "Bad", "chunk_id": 3474, "reasons": ["quote_not_found_in_chunk_3474"]}],
    )
    assert abstained is False
    assert partial is not None
    assert "Could not verify:" not in partial
    assert "unverified claim omitted" not in partial


def test_bm25_retriever_handles_minor_typo_like_peojects(school_db):
    from retrieval.lexical import BM25Retriever

    db = school_db
    db.add(
        Chunk(
            id=9901,
            tenant_id=1,
            index_run_id=1,
            source_id=13,
            document_id=1,
            chunk_index=1,
            content="PROJECTS Ragify Intelligent RAG Studio built with FastAPI and Next.js",
            content_hash="h_9901",
            token_estimate=12,
            source_version=1,
        )
    )
    db.add(
        Chunk(
            id=9902,
            tenant_id=1,
            index_run_id=1,
            source_id=13,
            document_id=1,
            chunk_index=2,
            content="Campus cafeteria hours and student union rules.",
            content_hash="h_9902",
            token_estimate=8,
            source_version=1,
        )
    )
    db.commit()

    ret = BM25Retriever()
    hits = ret.retrieve(db, "which peojects he have made", run_ids=[1], top_k=5)
    assert any(h["chunk_id"] == 9901 for h in hits)


def test_person_pronoun_followup_does_not_inject_semester_or_table_filters(school_db):
    from generation.condense import CondenseConfig, condense_query

    ctx = build_schema_context(school_db, source_ids=[11, 12, 13])
    history = [
        {"role": "user", "content": "give me his resume"},
        {
            "role": "assistant",
            "content": "RAJ A. GOHEL is studying BCA (Semester 4) and knows Machine Learning and Computer Science.",
        },
    ]
    mock_cond = FakeLLMClient(response=lambda p: "What projects has Raj A. Gohel made?")
    c_res = condense_query(
        "what projects have he made?",
        history,
        llm_client=mock_cond,
        schema_context=ctx,
        cfg=CondenseConfig(enabled=True, rule_skip_enabled=True),
    )
    assert c_res.used_llm is True
    assert "Semester 4" not in c_res.standalone_query
    assert "Raj" in c_res.standalone_query


def test_promote_same_section_prose_continuations_completes_committee_and_skips_rows(school_db):
    from retrieval.context import ContextConfig, promote_same_section_prose_continuations

    db = school_db
    doc = Document(id=22, tenant_id=1, source_id=13, title="Seminar Brochure")
    db.add(doc)
    db.flush()
    chunks_spec = [
        (9950, 10, "sec_comm", 1, "SEMINAR ORGANIZING COMMITTEE Patron Shri K. P. Swami"),
        (9951, 11, "sec_comm", 1, "Convenor Dr. Paresh R. Rathod Principal"),
        (9952, 12, "sec_comm", 1, "Seminar Co-Ordinator Dr. Kalpesh U. Gundigara"),
        (9953, 13, "sec_comm", 1, "Seminar Co-Ordinator Dr. Harin B. Bhatt"),
        (9954, 14, "sec_other", 1, "Unrelated section venue map"),
        (9955, 15, "sec_comm", 2, "Superseded version 2 committee"),
    ]
    for cid, cidx, sec, sv, txt in chunks_spec:
        db.add(
            Chunk(
                id=cid,
                tenant_id=1,
                index_run_id=1,
                source_id=13,
                document_id=22,
                chunk_index=cidx,
                section_id=sec,
                source_version=sv,
                origin="native_text",
                content=txt,
                content_hash=f"h_{cid}",
                token_estimate=12,
                metadata_={"source_name": "brochure.pdf"},
            )
        )
    db.commit()

    initial = [
        {
            "chunk_id": 9950,
            "source_id": 13,
            "document_id": 22,
            "record_id": None,
            "index_run_id": 1,
            "source_version": 1,
            "section_id": "sec_comm",
            "origin": "native_text",
            "content": "SEMINAR ORGANIZING COMMITTEE Patron Shri K. P. Swami",
            "metadata": {"source_name": "brochure.pdf"},
            "score": 0.85,
            "rank": 1,
        }
    ]
    expanded, promoted_ids = promote_same_section_prose_continuations(
        db, initial, ctx_cfg=ContextConfig(context_token_budget=2800)
    )
    assert set(promoted_ids) == {9951, 9952, 9953}
    assert 9954 not in promoted_ids
    assert 9955 not in promoted_ids
    assert {c["chunk_id"] for c in expanded} == {9950, 9951, 9952, 9953}


def test_verifier_handles_mermaid_diagrams_numbered_lists_inclusive_not_only_and_partial_caveats():
    import json
    from generation.verifier import verify_generated_answer

    ch = {
        "chunk_id": 9460,
        "content": (
            "UML stands for Unified Modeling Language. UML diagrams are not only made for developers "
            "but also for business users. It is also used to model non-software systems. "
            "The conceptual model has UML building blocks: Things, Relationships, Diagrams."
        ),
    }

    raw_json = json.dumps({
        "answer_segments": [
            {
                "text": (
                    "Based on the provided context, UML stands for Unified Modeling Language, and UML diagrams are made for developers and business users [9460]. "
                    "However, the provided context does not contain a complete syntax reference.\n\n"
                    "1. Things\n2. Relationships\n3. Diagrams\n\n"
                    "```mermaid\nflowchart TD\n  ClassName[\"UML Building Blocks\"] --> ThingsNode[\"Things\"]\n  ClassName --> RelNode[\"Relationships\"]\n```"
                ),
                "claims": [[
                    {
                        "claim": "UML stands for Unified Modeling Language and diagrams are made for developers and business users.",
                        "chunk_id": 9460,
                        "quote": "UML stands for Unified Modeling Language. UML diagrams are not only made for developers but also for business users.",
                    }
                ]],
            }
        ],
        "unanswered_parts": [],
    })

    v_res = verify_generated_answer(
        question="give me overview of uml with diagram",
        raw_output=raw_json,
        primary_chunks=[ch],
        gate_decision="pass",
    )
    assert v_res["passed"] is True, f"unexpected verifier failure: {v_res}"
    assert len(v_res["verified_segments"]) == 1
    assert "```mermaid" in v_res["verified_segments"][0]["text"]


def test_representative_doc_summary_fallback_runs_only_for_pure_summary_queries(school_db):
    from retrieval.pipeline import _is_pure_doc_summary_query, execute_pipeline

    assert _is_pure_doc_summary_query("summarize the current doc") is True
    assert _is_pure_doc_summary_query("give overview of this pdf") is True
    assert _is_pure_doc_summary_query("summarize Mars colonization plans") is False

    # Unanswerable off-topic query must NOT trigger representative summary fallback
    _, ev_off, _, _ = execute_pipeline(
        db=school_db,
        question="summarize Mars colonization plans",
        source_ids=[13],
        strategy="hybrid",
        embedder=FakeEmbedder(dim=384),
    )
    assert ev_off["passed"] is False

    # Pure "summarize the current doc" over a scoped doc retrieves representative chunks and passes
    cands, ev_sum, _, _ = execute_pipeline(
        db=school_db,
        question="summarize the current doc",
        source_ids=[13],
        top_k=5,
        strategy="hybrid",
        embedder=FakeEmbedder(dim=384),
    )
    assert ev_sum["passed"] is True
    assert ev_sum["signal"] == "document_summary_representative_chunks"
    assert len(cands) >= 1


def test_verifier_preserves_pdf_line_wraps_contrast_clauses_and_markdown_labels():
    import json
    from generation.verifier import verify_generated_answer

    chunks = [
        {
            "chunk_id": 9460,
            "content": "UML stands for Unified Modeling Language. UML was created by the Object Management Group (OMG).",
        },
        {
            "chunk_id": 9461,
            "content": "UML is not a programming language but tools can be used to generate code in various languages using UML diagrams.",
        },
        {
            "chunk_id": 7176,
            "content": (
                "Fundamental theorem of testing is that if a testing criterion is valid and reliable, "
                "if a set satisfying the criterion succeeds, \nthen the program contains no errors."
            ),
        },
    ]

    raw_json = json.dumps({
        "answer_segments": [
            {
                "text": (
                    "## Overview of UML\n\n"
                    "* **Definition:** UML stands for Unified Modeling Language [9460].\n"
                    "* **Origin:** UML was created by the Object Management Group (OMG) [9460].\n"
                    "* **Usage:** Tools can be used to generate code in various languages using UML diagrams [9461]."
                ),
                "claims": [
                    {
                        "claim": "UML stands for Unified Modeling Language.",
                        "chunk_id": 9460,
                        "quote": "UML stands for Unified Modeling Language.",
                    },
                    {
                        "claim": "UML was created by the Object Management Group (OMG).",
                        "chunk_id": 9460,
                        "quote": "UML was created by the Object Management Group (OMG).",
                    },
                    {
                        "claim": "Tools can be used to generate code in various languages using UML diagrams.",
                        "chunk_id": 9461,
                        "quote": "tools can be used to generate code in various languages using UML diagrams.",
                    },
                ],
            },
            {
                "text": (
                    "### Fundamental Theorem of Testing\n\n"
                    "- **Definition:** If a testing criterion is valid and reliable and a set succeeds, then the program contains no errors [7176]."
                ),
                "claims": [
                    {
                        "claim": "If a testing criterion is valid and reliable, if a set satisfying the criterion succeeds, then the program contains no errors.",
                        "chunk_id": 7176,
                        "quote": "Fundamental theorem of testing is that if a testing criterion is valid and reliable, if a set satisfying the criterion succeeds, \nthen the program contains no errors.",
                    }
                ],
            },
        ],
        "unanswered_parts": [],
    })

    v_res = verify_generated_answer(
        question="give me overview of uml and fundamental theorem of testing",
        raw_output=raw_json,
        primary_chunks=chunks,
        gate_decision="pass",
    )
    assert v_res["passed"] is True, f"unexpected failure: {v_res}"
    assert len(v_res["verified_segments"]) == 2


def test_verifier_repairs_stray_json_backslash_and_mermaid_class_diagram_nodes():
    from generation.verifier import parse_structured_answer, verify_generated_answer

    # Stray PDF backslash escape (\-) inside quote must not crash JSON parsing
    broken_json = (
        '```json\n'
        '{\n'
        '  "answer_segments": [\n'
        '    {\n'
        '      "text": "Class diagrams model classes, interfaces, associations, collaborations, and constraints [9509].\\n\\n'
        '```mermaid\\nclassDiagram\\n    class Elements {\\n        +Classes\\n        +Interfaces\\n    }\\n'
        '    ClassDiagram --> Elements : shows collection of\\n```",\n'
        '      "claims": [\n'
        '        {\n'
        '          "claim": "Class diagram shows a collection of classes, interfaces, associations, collaborations, and constraints.",\n'
        '          "chunk_id": 9509,\n'
        '          "quote": "testers and \\-✓ complete classes, interfaces, associations, collaborations, and constraints"\n'
        '        }\n'
        '      ]\n'
        '    }\n'
        '  ],\n'
        '  "unanswered_parts": []\n'
        '}\n'
        '```'
    )
    parsed = parse_structured_answer(broken_json)
    assert parsed["parsed_json"] is True
    ch = {
        "chunk_id": 9509,
        "content": (
            "testers and \\-✓ complete classes, interfaces, associations, collaborations, "
            "and constraints. Class diagram shows a collection of classes, interfaces, associations, collaborations, and constraints."
        ),
    }
    res = verify_generated_answer(
        question="explain class diagram with diagram",
        raw_output=broken_json,
        primary_chunks=[ch],
        gate_decision="pass",
    )
    assert res["passed"] is True, f"unexpected failure: {res}"
    assert "```mermaid" in res["verified_segments"][0]["text"]


def test_verifier_allows_multi_clause_contrast_claim_and_colon_verb_starts():
    import json
    from generation.verifier import verify_generated_answer

    chunks = [
        {
            "chunk_id": 9461,
            "content": "UML is not a programming language but tools can be used to generate code in various languages using UML diagrams.",
        },
        {
            "chunk_id": 9463,
            "content": "UML can be described as the successor of object-oriented (OO) analysis and design.",
        },
    ]
    good = json.dumps({
        "answer_segments": [
            {
                "text": (
                    "* **Language Scope**: UML is not a programming language, but tools can be used to generate code [9461].\n"
                    "* **Object-Oriented**: Serves as a successor of object-oriented analysis and design [9463]."
                ),
                "claims": [
                    {
                        "claim": "UML is not a programming language but tools can generate code in various languages using UML diagrams",
                        "chunk_id": 9461,
                        "quote": "UML is not a programming language but tools can be used to generate code in various languages using UML diagrams.",
                    },
                    {
                        "claim": "UML can be described as the successor of object-oriented (OO) analysis and design",
                        "chunk_id": 9463,
                        "quote": "UML can be described as the successor of object-oriented (OO) analysis and design.",
                    },
                ],
            }
        ],
        "unanswered_parts": [],
    })
    assert verify_generated_answer("what is uml", good, chunks, gate_decision="pass")["passed"] is True

    # Adversarial multi-clause flip must still be rejected
    bad = json.dumps({
        "answer_segments": [
            {
                "text": "UML is a programming language but tools cannot generate code [9461].",
                "claims": [
                    {
                        "claim": "UML is a programming language but tools cannot generate code",
                        "chunk_id": 9461,
                        "quote": "UML is not a programming language but tools can be used to generate code in various languages using UML diagrams.",
                    }
                ],
            }
        ],
        "unanswered_parts": [],
    })
    bad_res = verify_generated_answer("is uml a programming language", bad, chunks, gate_decision="pass")
    assert bad_res["passed"] is False
    assert "polarity_mismatch" in bad_res["reasons"]
