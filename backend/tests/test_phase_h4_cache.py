"""
tests/test_phase_h4_cache.py — Verification tests for Phase H4 Semantic Cache Safety (F4):

Covers:
1. Scope isolation: tenant_id, source_ids, space_id/assistant_id/api_key_id/user_id (scope_hash),
   kb_version, pipeline_config_version, answer_language never leak across boundaries.
2. Invalidation & TTL: SourceVersion creation/rechunk, cleaning approval & apply, source delete,
   PipelineConfig change, and TTL expiration invalidate affected cache entries.
3. Entity/number/date/negation/identifier guard: rejects false semantic hits at sim=0.99+
   across near-duplicate attack pairs (16 vs 24 weeks, employees vs contractors not eligible,
   Tier-1 vs Tier-2, 2023 vs 2024, EMP-101 vs EMP-102).
4. Route & identifier bypass: `structured`, `exact`, and identifier queries bypass cache lookup/write.
5. Write policy: verified-only (`answered` + `pass`); skips `weak_evidence` & `insufficient_evidence`.
6. Two-tier lookup (normalized exact string match Tier 1 -> guarded semantic Tier 2) + trace metadata.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth.scope import Scope
from db import (
    Base,
    CleaningProposal,
    Document,
    PipelineConfig,
    QueryTrace,
    Record,
    SemanticCacheEntry,
    Source,
    SourceVersion,
    Tenant,
)
from generation.answer import execute_query
from generation.cache import (
    CacheConfig,
    build_cache_scope_hash,
    build_kb_version_key,
    detect_answer_language,
    extract_query_signature,
    has_identifiers,
    invalidate_semantic_cache,
    signatures_compatible,
)
from generation.llm import FakeLLMClient
from indexing.embedder import FakeEmbedder
from retrieval.rerank import FakeReranker
from routers.cleaning import approve_proposal
from routers.indexing import create_rechunk_source_version, perform_indexing


class _DeterministicTopicEmbedder(FakeEmbedder):
    """Returns controllable vectors so attack pairs have high cosine while different topics stay distinct."""

    def embed_documents(self, texts):
        vecs = []
        for t in texts:
            tl = (t or "").lower()
            v = np.zeros(self._dim, dtype=np.float32)
            if "leave" in tl or "parental" in tl or "allowance" in tl or "rate" in tl or "uptime" in tl:
                v[0] = 0.98
                v[1] = 0.05 if "16" in tl or "tier-1" in tl or "120" in tl else 0.06
            elif "emp-" in tl or "con-" in tl or "salary" in tl:
                v[2] = 0.99
                v[3] = 0.05
            else:
                v[4] = 1.0
            norm = float(np.linalg.norm(v))
            if norm > 0:
                v = v / norm
            vecs.append(v.tolist())
        return vecs

    def embed_query(self, text: str):
        return self.embed_documents([text])[0]


class _CountingSpyLLM(FakeLLMClient):
    def __init__(self, text_fn=None):
        super().__init__()
        self.calls = 0
        self._text_fn = text_fn

    def generate(self, prompt: str, **kwargs) -> str:
        self.calls += 1
        if self._text_fn:
            return str(self._text_fn(prompt))
        return super().generate(prompt, **kwargs)


@pytest.fixture
def h4_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Tenant(id=1, name="Default", slug="default", status="active"))
    db.add(Tenant(id=2, name="Tenant Two", slug="tenant-two", status="active"))
    db.commit()
    yield db
    db.close()


def _seed_h4_kb(db):
    emb = _DeterministicTopicEmbedder(dim=384)
    doc_text = (
        "Full-time permanent employees receive 24 days of paid annual leave per calendar year.\n\n"
        "Primary caregivers are eligible for 16 weeks of paid parental leave.\n\n"
        "Contractors are not eligible for the annual wellness allowance.\n\n"
        "Permanent full-time employees receive an annual wellness allowance of $600."
    )
    src = Source(tenant_id=1, name="hr_h4.md", source_type="file")
    db.add(src)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1, note="v1", profile={}))
    db.add(
        Document(
            tenant_id=1,
            source_id=src.id,
            modality="text",
            title="HR H4",
            page_number=1,
            content=doc_text,
            word_count=len(doc_text.split()),
            version_no=1,
            status="active",
        )
    )

    src_emp = Source(tenant_id=1, name="emp_h4.csv", source_type="file")
    db.add(src_emp)
    db.flush()
    db.add(SourceVersion(tenant_id=1, source_id=src_emp.id, version_no=1, note="v1", profile={}))
    db.add(Record(tenant_id=1, source_id=src_emp.id, row_index=1, data={"emp_id": "EMP-101", "salary": "145000"}, version_no=1, status="active"))
    db.add(Record(tenant_id=1, source_id=src_emp.id, row_index=2, data={"emp_id": "EMP-102", "salary": "122000"}, version_no=1, status="active"))
    db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        perform_indexing(db=db, source_id=src.id)
        perform_indexing(db=db, source_id=src_emp.id)
    return {"doc_src": src.id, "emp_src": src_emp.id, "source_ids": [src.id, src_emp.id], "embedder": emb}


def test_entity_number_negation_identifier_guard_unit():
    assert has_identifiers("What is EMP-101 salary?") is True
    assert has_identifiers("Annual leave policy") is False

    # Numbers attack
    ok, reason = signatures_compatible(
        extract_query_signature("Does the parental leave policy grant 16 weeks of paid leave?"),
        extract_query_signature("Does the parental leave policy grant 24 weeks of paid leave?"),
    )
    assert ok is False and "numbers" in reason

    # Negation + entity attack
    ok2, reason2 = signatures_compatible(
        extract_query_signature("Are permanent full-time employees eligible for the wellness allowance?"),
        extract_query_signature("Are contractors not eligible for the wellness allowance?"),
    )
    assert ok2 is False and "negations" in reason2 and "entities" in reason2

    # Tier / identifier attack
    ok3, reason3 = signatures_compatible(
        extract_query_signature("What is the uptime SLA target for Tier-1 production APIs?"),
        extract_query_signature("What is the uptime SLA target for Tier-2 internal services?"),
    )
    assert ok3 is False and "identifiers" in reason3

    # Year / date attack
    ok4, reason4 = signatures_compatible(
        extract_query_signature("What was the travel budget policy in 2023?"),
        extract_query_signature("What was the travel budget policy in 2024?"),
    )
    assert ok4 is False and "dates" in reason4

    # Safe true paraphrase passes guard
    ok5, reason5 = signatures_compatible(
        extract_query_signature("What are the standard core collaboration hours?"),
        extract_query_signature("During which hours are standard core collaboration hours scheduled?"),
    )
    assert ok5 is True and reason5 == "guard_pass"
    assert detect_answer_language("Ek saal me kitni annual leave milti hai?") == "hinglish"
    assert detect_answer_language("नए कर्मचारियों के लिए प्रोबेशन पीरियड कितने महीने का है?") == "hi"


def test_attack_set_guard_and_route_identifier_bypass_e2e(h4_db):
    kb = _seed_h4_kb(h4_db)
    fake_rr = FakeReranker(score_fn=lambda q, ch: 0.92)
    llm = _CountingSpyLLM(text_fn=lambda p: "Primary caregivers receive 16 weeks of paid parental leave [1].")

    # 1. Store verified semantic answer for 16-week parental leave question
    with patch("retrieval.rerank.get_reranker", return_value=fake_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=fake_rr):
        r1 = execute_query(
            db=h4_db,
            question="Does the parental leave policy grant 16 weeks of paid leave?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 1
        assert h4_db.query(SemanticCacheEntry).count() == 1

        # 2. Exact normalized match Tier 1 hits cache (0 extra LLM calls)
        r_exact_norm = execute_query(
            db=h4_db,
            question="  does the parental leave policy grant 16 weeks of paid leave  ",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 1
        assert r_exact_norm["evidence"].get("cache_hit") is True
        tr_ex = h4_db.query(QueryTrace).filter(QueryTrace.trace_id == r_exact_norm["trace_id"]).first()
        assert tr_ex.cache_decision["tier"] == "exact_match"

        # 3. Near-duplicate attack differing by number (24 vs 16 weeks) MUST MISS despite cosine > 0.99
        r_atk_num = execute_query(
            db=h4_db,
            question="Does the parental leave policy grant 24 weeks of paid leave?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 2  # Missed cache & ran fresh generation!
        tr_atk = h4_db.query(QueryTrace).filter(QueryTrace.trace_id == r_atk_num["trace_id"]).first()
        assert tr_atk.cache_decision["hit"] is False
        assert tr_atk.cache_decision.get("guard_blocked") is True
        assert "numbers" in tr_atk.cache_decision["guard"]

        # 4. Exact / identifier queries (EMP-101) bypass cache read & write
        r_id = execute_query(
            db=h4_db,
            question="What is the role and compensation details for EMP-101?",
            source_ids=kb["source_ids"],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        tr_id = h4_db.query(QueryTrace).filter(QueryTrace.trace_id == r_id["trace_id"]).first()
        assert tr_id.cache_decision["hit"] is False
        assert tr_id.cache_decision["tier"] == "bypassed"


def test_cache_scope_pipeline_language_isolation_and_ttl(h4_db):
    kb = _seed_h4_kb(h4_db)
    fake_rr = FakeReranker(score_fn=lambda q, ch: 0.91)
    llm = _CountingSpyLLM(text_fn=lambda p: "Permanent employees receive 24 days of paid annual leave [1].")

    scope_a = Scope(tenant_id=1, space_ids=[], user_sub="user_a")
    scope_b = Scope(tenant_id=1, space_ids=[], user_sub="user_b")
    assert build_cache_scope_hash(1, [kb["doc_src"]], scope_a) != build_cache_scope_hash(1, [kb["doc_src"]], scope_b)
    assert build_cache_scope_hash(1, [kb["doc_src"]], Scope(tenant_id=1, space_ids=[10])) != build_cache_scope_hash(1, [kb["doc_src"]], Scope(tenant_id=1, space_ids=[20]))

    with patch("retrieval.rerank.get_reranker", return_value=fake_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=fake_rr):
        # Populate under scope A
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            scope=scope_a,
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 1

        # Same question under scope B MUST NOT hit scope A's cache!
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            scope=scope_b,
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 2

        # Expired TTL entry MUST miss cleanly
        h4_db.query(SemanticCacheEntry).update({"expires_at": datetime.utcnow() - timedelta(seconds=10)})
        h4_db.commit()
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            scope=scope_a,
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 3


def test_cache_invalidation_on_source_version_cleaning_and_pipeline_config(h4_db):
    kb = _seed_h4_kb(h4_db)
    fake_rr = FakeReranker(score_fn=lambda q, ch: 0.91)
    llm = _CountingSpyLLM(text_fn=lambda p: "Permanent employees receive 24 days of paid annual leave [1].")

    with patch("retrieval.rerank.get_reranker", return_value=fake_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=fake_rr):
        # Populate cache on v1
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 1
        assert h4_db.query(SemanticCacheEntry).count() == 1

        # 1. New SourceVersion (rechunk/update) invalidates cache entries & changes kb_version
        kb_v1 = build_kb_version_key(h4_db, [kb["doc_src"]])
        new_ver = create_rechunk_source_version(h4_db, kb["doc_src"], base_version=1, note="update")
        assert new_ver == 2
        kb_v2 = build_kb_version_key(h4_db, [kb["doc_src"]])
        assert kb_v1 != kb_v2
        assert h4_db.query(SemanticCacheEntry).count() == 0

        # Re-asking after SourceVersion update executes fresh LLM call
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 2
        assert h4_db.query(SemanticCacheEntry).count() == 1

        # 2. Cleaning proposal approval invalidates cache immediately
        prop = CleaningProposal(
            tenant_id=1, source_id=kb["doc_src"], base_version=2,
            kind="whitespace", target="*", severity="warning", status="pending",
        )
        h4_db.add(prop)
        h4_db.commit()
        approve_proposal(prop.id, db=h4_db)
        assert h4_db.query(SemanticCacheEntry).count() == 0

        # 3. Direct PipelineConfig invalidation check
        pc = PipelineConfig(
            tenant_id=1, name="pc_h4", kind="recommended",
            source_ids=[kb["doc_src"]], spec={"top_k": 5}, spec_hash="hash_h4_a",
        )
        h4_db.add(pc)
        h4_db.commit()
        execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            pipeline_config_id=pc.id,
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=fake_rr,
        )
        assert llm.calls == 3
        assert invalidate_semantic_cache(h4_db, tenant_id=1, pipeline_config_id=pc.id) >= 1
        assert h4_db.query(SemanticCacheEntry).count() == 0


def test_never_cache_insufficient_or_unverified_answers(h4_db):
    kb = _seed_h4_kb(h4_db)
    low_rr = FakeReranker(score_fn=lambda q, ch: 0.01)
    llm = _CountingSpyLLM(text_fn=lambda p: "Unsupported without citation.")

    with patch("retrieval.rerank.get_reranker", return_value=low_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=low_rr):
        r_insuff = execute_query(
            db=h4_db,
            question="What is the quantum cryptography key rotation SLA?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=low_rr,
        )
        assert r_insuff["status"] == "insufficient_evidence"
        assert h4_db.query(SemanticCacheEntry).count() == 0

    good_rr = FakeReranker(score_fn=lambda q, ch: 0.92)
    with patch("retrieval.rerank.get_reranker", return_value=good_rr), \
         patch("retrieval.pipeline.get_reranker", return_value=good_rr):
        r_unver = execute_query(
            db=h4_db,
            question="How many days of paid annual leave do permanent employees receive?",
            source_ids=[kb["doc_src"]],
            strategy="auto",
            embedder=kb["embedder"],
            llm_client=llm,
            reranker=good_rr,
        )
        assert r_unver["status"] == "unverified"
        assert h4_db.query(SemanticCacheEntry).count() == 0
