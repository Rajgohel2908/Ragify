"""
tests/test_phase_h2_gate.py — Verification tests for Phase H2 Retrieval Quality & Calibrated Evidence Gate (F2):

Covers:
1. resolve_gate_config(): calibrated defaults, legacy baseline PipelineConfig opt-out,
   use_rerank=False variant opt-out, custom threshold 'unmeasured_default' labeling.
2. Multi-scale signal separation in extract_gate_signals() & evaluate_calibrated_gate():
   RRF scores never conflated with cross-encoder sigmoid or dense cosine; 3-tier outputs
   (pass | weak_evidence | insufficient_evidence) verified on real edge cases.
3. Reranker on all non-structured routes (exact, semantic, complex) retrieving candidates_n=30
   via FakeReranker while preserving PassThroughReranker fallback to hybrid.
4. Legacy A/B mode preserves legacy rank/score gating for regression comparison.
5. weak_evidence behavior: prepends visible uncertainty note, triggers strict verification
   (failing unverified claims to status="unverified" / QueryTrace final_status="verification_failed"),
   and never stores weak_evidence answers in SemanticCacheEntry.
6. insufficient_evidence behavior: zero LLM calls, keeps answer=None for backward compatibility,
   surfaces searched sources and missing query terms via evidence["message"] and
   resp["insufficient_evidence_reason"].
7. execute_query_stream(): calibrated gate, weak_evidence note, and insufficient_evidence_reason.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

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
from generation.llm import FakeLLMClient
from indexing.embedder import FakeEmbedder
from retrieval.gate import (
    GATE_CALIBRATION_PROVENANCE,
    GateConfig,
    compute_query_term_coverage,
    evaluate_calibrated_gate,
    extract_gate_signals,
    resolve_gate_config,
)
from retrieval.pipeline import evaluate_evidence_gate, execute_pipeline
from retrieval.rerank import FakeReranker, PassThroughReranker
from routers.indexing import perform_indexing


@pytest.fixture
def h2_db():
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


class _TopicAlignedEmbedder(FakeEmbedder):
    """Deterministic unit-vector embedder giving realistic cosine (~0.85) on annual/leave/EMP-101 queries."""

    def embed_documents(self, texts):
        import numpy as np
        vecs = []
        for t in texts:
            tl = (t or "").lower()
            v = np.zeros(self._dim, dtype=np.float32)
            if "annual" in tl or "leave" in tl or "permanent" in tl:
                v[0] = 0.9
                v[1] = 0.4
            elif "emp-101" in tl or "priya" in tl or "salary" in tl:
                v[2] = 0.9
                v[3] = 0.4
            else:
                v[4] = 1.0
            norm = float(np.linalg.norm(v))
            if norm > 0:
                v = v / norm
            vecs.append(v.tolist())
        return vecs

    def embed_query(self, text: str):
        return self.embed_documents([text])[0]


def _seed_h2_kb(db):
    emb = _TopicAlignedEmbedder(dim=384)
    doc_text = (
        "Full-time permanent employees receive 24 days of paid annual leave per calendar year.\n\n"
        "Sick leave requires a doctor certificate when exceeding 3 consecutive workdays.\n\n"
        "Employee EMP-101 is Priya Nair in Engineering with annual compensation 145000 INR."
    )
    src_doc = Source(tenant_id=1, name="hr_policy_h2.md", source_type="file")
    db.add(src_doc)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=src_doc.id, version_no=1, note="h2", profile={}))
    db.add(
        Document(
            tenant_id=1,
            source_id=src_doc.id,
            modality="text",
            title="HR Policy H2",
            page_number=1,
            content=doc_text,
            word_count=len(doc_text.split()),
            version_no=1,
            status="active",
            metadata_={"document_title": "HR Policy H2"},
        )
    )

    src_emp = Source(tenant_id=1, name="staff_h2.csv", source_type="file")
    db.add(src_emp)
    db.flush()
    profile = {
        "columns": {
            "emp_id": {"role": "identifier", "distinct_count": 2, "sample_values": ["EMP-101", "EMP-102"]},
            "department": {"role": "category", "distinct_count": 2, "sample_values": ["Engineering", "Finance"]},
            "salary": {"role": "numeric", "distinct_count": 2, "sample_values": ["145000", "122000"]},
        }
    }
    db.add(SourceVersion(tenant_id=1, source_id=src_emp.id, version_no=1, note="h2", profile=profile))
    for i, row in enumerate(
        [
            {"emp_id": "EMP-101", "department": "Engineering", "salary": "145000"},
            {"emp_id": "EMP-102", "department": "Finance", "salary": "122000"},
        ],
        start=1,
    ):
        db.add(Record(tenant_id=1, source_id=src_emp.id, row_index=i, data=row, version_no=1, status="active"))
    db.add(ColumnRole(tenant_id=1, source_id=src_emp.id, column_name="emp_id", role="identifier", confirmed=True))
    db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        perform_indexing(db=db, source_id=src_doc.id, chunk_size=120, chunk_overlap=0)
        perform_indexing(db=db, source_id=src_emp.id, chunk_size=120, chunk_overlap=0)
    return {"doc_id": src_doc.id, "emp_id": src_emp.id, "source_ids": [src_doc.id, src_emp.id], "embedder": emb}


class _SpyLLM(FakeLLMClient):
    """Spy LLM client tracking actual generation calls and returning controlled responses."""

    def __init__(self, text_fn=None):
        super().__init__()
        self.calls = 0
        self._text_fn = text_fn

    def generate(self, prompt: str, **kwargs) -> str:
        self.calls += 1
        if self._text_fn is not None:
            return str(self._text_fn(prompt))
        return super().generate(prompt, **kwargs)

    def generate_stream(self, prompt: str, **kwargs):
        self.calls += 1
        if self._text_fn is not None:
            yield str(self._text_fn(prompt))
            return
        yield from super().generate_stream(prompt, **kwargs)


def test_resolve_gate_config_defaults_legacy_and_unmeasured():
    base_model = GateConfig()
    assert base_model.mode == "calibrated"
    assert base_model.rerank_all_routes is True
    assert base_model.candidates_n == 30
    assert base_model.calibration_source == GATE_CALIBRATION_PROVENANCE

    default_cfg = resolve_gate_config()
    assert default_cfg.mode == "calibrated"
    assert default_cfg.rerank_all_routes is True
    assert default_cfg.calibration_source == GATE_CALIBRATION_PROVENANCE

    explicit_pc = PipelineConfig(
        tenant_id=1,
        name="h2_calibrated",
        kind="calibrated",
        spec={"retrieval": {"candidates_n": 30, "rerank_all_routes": True}},
    )
    resolved_pc = resolve_gate_config(pipeline_cfg=explicit_pc)
    assert resolved_pc.candidates_n == 30
    assert resolved_pc.rerank_all_routes is True

    legacy_pc = PipelineConfig(tenant_id=1, name="baseline_v1", kind="baseline", spec={})
    legacy_cfg = resolve_gate_config(pipeline_cfg=legacy_pc)
    assert legacy_cfg.mode == "legacy"
    assert legacy_cfg.rerank_all_routes is False
    assert legacy_cfg.candidates_n == 20
    assert legacy_cfg.calibration_source == "legacy_baseline"

    variant_off = resolve_gate_config(variant={"use_rerank": False})
    assert variant_off.mode == "legacy"
    assert variant_off.rerank_all_routes is False

    custom_cfg = resolve_gate_config(variant={"gate": {"rerank_fail": 0.12}})
    assert custom_cfg.rerank_fail == pytest.approx(0.12)
    assert custom_cfg.calibration_source == "unmeasured_default"

    from evaluation.provenance import capture_provenance
    prov = capture_provenance("abc123", variant={"rerank_all_routes": True, "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"})
    assert prov["reranker_used"] is True
    assert prov["reranker"] == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


def test_calibrated_gate_multi_scale_separation_and_three_tiers():
    # High RRF/dense candidate MUST NOT fool calibrated rerank gate when cross-encoder says irrelevant
    junk_cands = [
        {
            "chunk_id": 1,
            "content": "Unrelated office catering schedule for Friday lunch.",
            "score": 0.99,  # simulate external/legacy score field
            "signals": {"rrf_score": 0.032, "dense_score": 0.18, "lexical_score": 0.4, "rerank_score": 0.02},
        }
    ]
    res_fail = evaluate_calibrated_gate(
        "hybrid_rerank",
        junk_cands,
        question="What is the quantum cryptography key rotation SLA?",
        searched_sources=["hr_policy.md", "staff.csv"],
    )
    assert res_fail["passed"] is False
    assert res_fail["decision"] == "insufficient_evidence"
    assert res_fail["signal"] == "low_rerank_score"
    assert "hr_policy.md" in res_fail["message"]
    assert "quantum" in res_fail["message"]

    # Borderline rerank score -> weak_evidence (passes gate, flagged weak)
    weak_cands = [
        {
            "chunk_id": 2,
            "content": "Annual leave policy mentions permanent employees receive 24 days leave.",
            "score": 0.35,
            "signals": {"rrf_score": 0.031, "dense_score": 0.48, "lexical_score": 3.2, "rerank_score": 0.35},
        },
        {
            "chunk_id": 3,
            "content": "Probation policy covers initial onboarding period.",
            "score": 0.10,
            "signals": {"rrf_score": 0.025, "dense_score": 0.25, "lexical_score": 0.5, "rerank_score": 0.10},
        },
    ]
    res_weak = evaluate_calibrated_gate(
        "hybrid_rerank",
        weak_cands,
        question="How many annual leave days do permanent employees receive?",
        searched_sources=["hr_policy.md"],
    )
    assert res_weak["passed"] is True
    assert res_weak["decision"] == "weak_evidence"
    assert res_weak["signal"] == "borderline_rerank_score"

    # Strong cross-encoder + high lexical coverage + strong margin -> pass
    strong_cands = [
        {
            "chunk_id": 2,
            "content": "Full-time permanent employees receive 24 days of paid annual leave per calendar year.",
            "score": 0.92,
            "signals": {"rrf_score": 0.033, "dense_score": 0.65, "lexical_score": 5.5, "rerank_score": 0.92},
        },
        {
            "chunk_id": 3,
            "content": "Sick leave requires a doctor certificate.",
            "score": 0.08,
            "signals": {"rrf_score": 0.021, "dense_score": 0.22, "lexical_score": 0.4, "rerank_score": 0.08},
        },
    ]
    res_pass = evaluate_calibrated_gate(
        "hybrid_rerank",
        strong_cands,
        question="How many annual leave days do permanent employees receive?",
        searched_sources=["hr_policy.md"],
    )
    assert res_pass["passed"] is True
    assert res_pass["decision"] == "pass"
    assert res_pass["values"]["top_rerank"] == pytest.approx(0.92)
    assert res_pass["values"]["rerank_margin"] == pytest.approx(0.84)
    assert res_pass["values"]["key_term_coverage"] >= 0.8

    # Legacy gate remains switchable for A/B comparison
    legacy_res = evaluate_evidence_gate(
        "hybrid",
        junk_cands,
        min_score=0.30,
        min_bm25=0.5,
        min_rerank=0.05,
        question="What is the quantum cryptography key rotation SLA?",
        gate_config=GateConfig(mode="legacy"),
    )
    assert legacy_res["passed"] is False


def test_query_term_coverage_handles_hinglish_and_empty():
    cov, matched, missing = compute_query_term_coverage(
        "permanent employees ko kitni annual leave milti hai?",
        [{"content": "Full-time permanent employees receive 24 days of paid annual leave."}],
    )
    assert "permanent" in matched
    assert "employees" in matched
    assert "annual" in matched
    assert "leave" in matched
    assert "milti" in missing
    assert 0.5 <= cov < 1.0


def test_reranker_invoked_on_all_non_structured_routes_and_passthrough_fallback(h2_db):
    kb = _seed_h2_kb(h2_db)
    fake_rr = FakeReranker(score_fn=lambda q, ch: 0.91)
    llm = _SpyLLM(text_fn=lambda p: "Annual leave is 24 days [1]." if "[1]" in p else "Employee EMP-101 is Priya Nair [1].")

    # 1. Semantic route with auto strategy promotes to hybrid_rerank and invokes reranker with N=30 depth
    with patch("retrieval.rerank.get_reranker", return_value=fake_rr):
        res_sem = execute_query(
            db=h2_db,
            question="What is the paid annual leave entitlement for permanent employees?",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
            gate_config=GateConfig(candidates_n=30),
        )
    assert res_sem["evidence"]["strategy"] == "hybrid_rerank"
    q_rec = h2_db.query(QueryRecord).filter(QueryRecord.id == res_sem["query_id"]).first()
    assert q_rec.route_info["executed_strategy"] == "hybrid_rerank"
    assert fake_rr.call_count == 1
    assert res_sem["evidence"]["decision"] == "pass"

    # 2. Exact route (EMP-101 lookup) ALSO runs hybrid_rerank when non-structured
    fake_rr2 = FakeReranker(score_fn=lambda q, ch: 0.93 if "EMP-101" in ch.get("content", "") else 0.1)
    with patch("retrieval.rerank.get_reranker", return_value=fake_rr2):
        res_exact = execute_query(
            db=h2_db,
            question="Tell me the role and details for EMP-101",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr2,
        )
    assert res_exact["route"]["route"] in ("exact", "semantic", "complex")
    if res_exact["route"]["route"] != "structured":
        assert res_exact["evidence"]["strategy"] == "hybrid_rerank"
        assert fake_rr2.call_count >= 1

    # 3. PassThroughReranker fallback gracefully executes hybrid without neural model
    pt_rr = PassThroughReranker()
    with patch("retrieval.rerank.get_reranker", return_value=pt_rr):
        chunks, ev, _, _ = execute_pipeline(
            db=h2_db,
            question="How many annual leave days do employees get?",
            source_ids=kb["source_ids"],
            strategy="hybrid",
            embedder=kb["embedder"],
            reranker=pt_rr,
            gate_config=GateConfig(mode="calibrated", rerank_all_routes=False),
        )
    assert len(chunks) > 0
    assert ev["strategy"] == "hybrid"


def test_insufficient_evidence_skips_llm_and_reports_searched_sources_and_missing_terms(h2_db):
    kb = _seed_h2_kb(h2_db)
    low_rr = FakeReranker(score_fn=lambda q, ch: 0.01)
    llm = _SpyLLM()

    with patch("retrieval.rerank.get_reranker", return_value=low_rr):
        res = execute_query(
            db=h2_db,
            question="What is the blockchain zero-knowledge proof audit cadence?",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=low_rr,
        )

    assert llm.calls == 0
    assert res["status"] == "insufficient_evidence"
    assert res["answer"] is None
    assert res["evidence"]["decision"] == "insufficient_evidence"
    msg = res["insufficient_evidence_reason"] or res["evidence"]["message"]
    assert "hr_policy_h2.md" in msg or "staff_h2.csv" in msg
    assert "blockchain" in msg

    tr = h2_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert tr.gate_decision == "insufficient_evidence"
    assert tr.final_status == "insufficient_evidence"
    assert isinstance(tr.gate_inputs, dict)
    assert tr.gate_inputs.get("decision") == "insufficient_evidence"


def test_weak_evidence_adds_note_strict_verification_and_no_cache(h2_db):
    kb = _seed_h2_kb(h2_db)
    borderline_rr = FakeReranker(score_fn=lambda q, ch: 0.30)

    # 1. Grounded weak_evidence response -> uncertainty note prepended, NOT cached
    grounded_llm = _SpyLLM(
        text_fn=lambda p: "Permanent employees receive 24 days of paid annual leave [1]."
    )
    with patch("retrieval.rerank.get_reranker", return_value=borderline_rr):
        res_ok = execute_query(
            db=h2_db,
            question="What is the paid annual leave entitlement for permanent employees?",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=grounded_llm,
            reranker=borderline_rr,
        )
    assert res_ok["evidence"]["decision"] == "weak_evidence"
    assert res_ok["uncertainty_note"] is not None
    assert "Weak Evidence" in res_ok["answer"]
    assert res_ok["status"] == "answered"
    assert h2_db.query(SemanticCacheEntry).count() == 0

    # 2. Ungrounded claim on weak_evidence -> strict verification marks unverified / verification_failed
    hallucinating_llm = _SpyLLM(
        text_fn=lambda p: "Permanent employees receive 99 days of paid annual leave and free moon trips [1]."
    )
    with patch("retrieval.rerank.get_reranker", return_value=borderline_rr):
        res_bad = execute_query(
            db=h2_db,
            question="What is the paid annual leave entitlement for permanent employees?",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=hallucinating_llm,
            reranker=borderline_rr,
        )
    assert res_bad["status"] == "unverified"
    q_bad = h2_db.query(QueryRecord).filter(QueryRecord.id == res_bad["query_id"]).first()
    assert q_bad.route_info.get("strict_verification") is True
    assert q_bad.route_info.get("strict_verification_failed") is True
    tr = h2_db.query(QueryTrace).filter(QueryTrace.trace_id == res_bad["trace_id"]).first()
    assert tr.gate_decision == "weak_evidence"
    assert tr.final_status == "verification_failed"


def test_stream_query_emits_weak_evidence_note_and_insufficient_reason(h2_db):
    kb = _seed_h2_kb(h2_db)
    low_rr = FakeReranker(score_fn=lambda q, ch: 0.01)
    llm = _SpyLLM(text_fn=lambda p: "Permanent employees receive 24 days of paid annual leave [1].")

    with patch("retrieval.rerank.get_reranker", return_value=low_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=low_rr):
        evts_fail = list(
            execute_query_stream(
                db=h2_db,
                question="What is the quantum cryptography key rotation SLA?",
                source_ids=kb["source_ids"],
                strategy="auto",
                embedder=kb["embedder"],
                llm_client=llm,
                reranker=low_rr,
            )
        )
    done_fail = [e["result"] for e in evts_fail if e.get("type") == "done"][-1]
    assert llm.calls == 0
    assert done_fail["status"] == "insufficient_evidence"
    assert done_fail["insufficient_evidence_reason"]
    assert "quantum" in done_fail["insufficient_evidence_reason"]

    weak_rr = FakeReranker(score_fn=lambda q, ch: 0.30)
    with patch("retrieval.rerank.get_reranker", return_value=weak_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=weak_rr):
        evts_weak = list(
            execute_query_stream(
                db=h2_db,
                question="What is the paid annual leave entitlement for permanent employees?",
                source_ids=kb["source_ids"],
                strategy="auto",
                embedder=kb["embedder"],
                llm_client=llm,
                reranker=weak_rr,
            )
        )
    done_weak = [e["result"] for e in evts_weak if e.get("type") == "done"][-1]
    assert done_weak["evidence"]["decision"] == "weak_evidence"
    assert done_weak["uncertainty_note"] is not None
    assert "Weak Evidence" in done_weak["answer"]
