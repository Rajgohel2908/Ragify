"""
Phase H7 Verification Suite: Infrastructure & Embeddings (F9, F10).

Covers:
1. InfraConfig resolution & PipelineConfig A/B toggles.
2. Query/passage prefix injection in embedders.
3. BM25Retriever source-update / DB-reset immediate consistency.
4. Multi-model ChunkEmbedding isolation, atomic switch, and rollback (never mix models/dims).
5. PostgreSQL + pgvector 0.8.6 tests (@pytest.mark.pg):
   - Filtered HNSW iterative_scan narrow source_ids recall vs exact brute-force oracle.
   - PostgresFTSRetriever (content_tsv + GIN) immediate transactional consistency & Hindi/Hinglish/ID match.
   - Multi-model partial HNSW index creation & tenant isolation on chunk_embeddings.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import (
    Base,
    Chunk,
    ChunkEmbedding,
    IndexRun,
    SemanticCacheEntry,
    Source,
    Tenant,
    set_tenant_context,
)
from indexing.embedder import FakeEmbedder
from indexing.reembed import ensure_model_hnsw_index, reembed_source_for_model, rollback_source_embed_model
from retrieval.dense import retrieve_dense
from retrieval.infra import InfraConfig, infer_embedder_spec, resolve_infra_config
from retrieval.lexical import BM25Retriever, PostgresFTSRetriever


@pytest.fixture
def sqlite_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = SessionLocal()
    db.add(Tenant(id=1, name="Default", slug="default", status="active"))
    db.commit()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def test_infra_config_resolution_and_presets():
    baseline_cfg = SimpleNamespace(kind="baseline", spec={})
    base_infra = resolve_infra_config(pipeline_cfg=baseline_cfg)
    assert base_infra.iterative_scan == "off"
    assert base_infra.hnsw_ef_search == 40
    assert base_infra.lexical_backend == "bm25"
    assert base_infra.version == "infra-v1"

    e5_infra = resolve_infra_config(variant={"infra": {"embed_model": "intfloat/multilingual-e5-small"}})
    assert e5_infra.embed_dim == 384
    assert e5_infra.embed_max_tokens == 512
    assert e5_infra.query_prefix == "query: "
    assert e5_infra.passage_prefix == "passage: "

    bge_spec = infer_embedder_spec("BAAI/bge-small-en-v1.5")
    assert bge_spec["dim"] == 384
    assert bge_spec["max_tokens"] == 512
    assert "Represent this sentence" in bge_spec["query_prefix"]


def test_embedder_applies_query_and_passage_prefixes():
    no_prefix = FakeEmbedder(dim=32, model_name="plain")
    with_prefix = FakeEmbedder(dim=32, model_name="e5", query_prefix="query: ", passage_prefix="passage: ")

    assert no_prefix.embed_query("annual leave") != with_prefix.embed_query("annual leave")
    assert no_prefix.embed_documents(["annual leave"])[0] != with_prefix.embed_documents(["annual leave"])[0]


def test_bm25_immediate_consistency_on_source_update(sqlite_db):
    src = Source(tenant_id=1, source_type="file", name="policy.txt")
    sqlite_db.add(src)
    sqlite_db.flush()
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
    sqlite_db.add(run)
    sqlite_db.flush()
    ch1 = Chunk(
        tenant_id=1,
        index_run_id=run.id,
        source_id=src.id,
        chunk_index=0,
        content="Travel allowance limit is 1500 INR per day.",
        content_hash="h1",
        token_estimate=10,
        source_version=1,
    )
    ch2 = Chunk(
        tenant_id=1,
        index_run_id=run.id,
        source_id=src.id,
        chunk_index=1,
        content="Cafeteria timings are 8am to 7pm on weekdays.",
        content_hash="h2",
        token_estimate=10,
        source_version=1,
    )
    ch3 = Chunk(
        tenant_id=1,
        index_run_id=run.id,
        source_id=src.id,
        chunk_index=2,
        content="Parking badge renewal takes three working days.",
        content_hash="h3",
        token_estimate=8,
        source_version=1,
    )
    sqlite_db.add_all([ch1, ch2, ch3])
    sqlite_db.commit()

    bm25 = BM25Retriever(cache_capacity=4)
    hits_v1 = bm25.retrieve(sqlite_db, "Travel allowance limit", [run.id], top_k=5)
    assert len(hits_v1) == 1 and "1500" in hits_v1[0]["content"]

    # Mutate content & bump source_version WITHOUT manual cache eviction: fingerprint check must invalidate stale index
    ch1.content = "Travel allowance limit is 2500 INR per day with manager approval."
    ch1.source_version = 2
    sqlite_db.commit()

    hits_v2 = bm25.retrieve(sqlite_db, "2500 manager approval", [run.id], top_k=5)
    assert len(hits_v2) == 1 and "2500" in hits_v2[0]["content"]
    stale_hits = bm25.retrieve(sqlite_db, "1500", [run.id], top_k=5)
    assert stale_hits == []


def test_multimodel_isolation_atomic_switch_and_rollback(sqlite_db):
    minilm_emb = FakeEmbedder(dim=384, model_name="sentence-transformers/all-MiniLM-L6-v2")
    e5_emb = FakeEmbedder(dim=384, model_name="intfloat/multilingual-e5-small", query_prefix="query: ", passage_prefix="passage: ")

    src = Source(tenant_id=1, source_type="file", name="handbook.txt")
    sqlite_db.add(src)
    sqlite_db.flush()
    run = IndexRun(
        tenant_id=1,
        source_id=src.id,
        source_version=1,
        embed_model="sentence-transformers/all-MiniLM-L6-v2",
        embed_dim=384,
        chunk_size=400,
        chunk_overlap=50,
        chunk_count=2,
        status="completed",
    )
    sqlite_db.add(run)
    sqlite_db.flush()

    c1_text = "Permanent staff receive 24 days annual leave."
    c2_text = "Contractors receive 0 paid leave days."
    v1, v2 = minilm_emb.embed_documents([c1_text, c2_text])
    sqlite_db.add_all([
        Chunk(tenant_id=1, index_run_id=run.id, source_id=src.id, chunk_index=0, content=c1_text, content_hash="c1", token_estimate=8, embedding=v1),
        Chunk(tenant_id=1, index_run_id=run.id, source_id=src.id, chunk_index=1, content=c2_text, content_hash="c2", token_estimate=8, embedding=v2),
    ])
    # Seed semantic cache entry that should be invalidated on switch/rollback
    sqlite_db.add(SemanticCacheEntry(
        tenant_id=1,
        scope_key=str(src.id),
        index_version_key="v1",
        question="annual leave?",
        question_embedding=v1,
        answer="24 days",
        citations=[],
    ))
    sqlite_db.commit()

    # Querying an unindexed 1024-dim model must fail closed (never compare MiniLM 384d vectors against bge-m3 1024d!)
    unindexed_res, _, _ = retrieve_dense(
        sqlite_db,
        "annual leave",
        [src.id],
        embedder=FakeEmbedder(dim=1024, model_name="BAAI/bge-m3"),
        infra_config=InfraConfig(embed_model="BAAI/bge-m3", embed_dim=1024),
    )
    assert unindexed_res == []

    # Re-embed into model-isolated chunk_embeddings + atomic switch
    re_info = reembed_source_for_model(
        sqlite_db,
        source_id=src.id,
        embed_model="intfloat/multilingual-e5-small",
        embedder=e5_emb,
        activate=True,
    )
    assert re_info["chunks_embedded"] == 2
    assert re_info["activated"] is True
    sqlite_db.refresh(src)
    assert src.active_embed_model == "intfloat/multilingual-e5-small"
    assert src.previous_embed_model == "sentence-transformers/all-MiniLM-L6-v2"
    # Semantic cache cleared on switch
    assert sqlite_db.query(SemanticCacheEntry).filter(SemanticCacheEntry.tenant_id == 1).count() == 0

    # Querying using e5 model retrieves from chunk_embeddings cleanly
    e5_hits, _, _ = retrieve_dense(
        sqlite_db,
        c1_text,
        [src.id],
        embedder=e5_emb,
        infra_config=InfraConfig(embed_model="intfloat/multilingual-e5-small", embed_dim=384),
    )
    assert len(e5_hits) == 2
    assert e5_hits[0]["content"] == c1_text

    # Atomic rollback reverts active_embed_model cleanly
    rb = rollback_source_embed_model(sqlite_db, src.id)
    assert rb["active_embed_model"] == "sentence-transformers/all-MiniLM-L6-v2"
    sqlite_db.refresh(src)
    assert src.active_embed_model == "sentence-transformers/all-MiniLM-L6-v2"


# ---------------------------------------------------------------------------
# PostgreSQL 18.6 + pgvector 0.8.6 Verification Tests
# ---------------------------------------------------------------------------

def _pg_session_factory():
    from db_test_guard import require_test_database_url
    url = require_test_database_url()
    eng = create_engine(url, pool_pre_ping=True)
    return eng, sessionmaker(bind=eng, autoflush=False, autocommit=False)


def _norm_vec(base: np.ndarray, noise: float = 0.0, rng: np.random.RandomState = None) -> list:
    v = base.copy()
    if noise > 0 and rng is not None:
        v = v + noise * rng.randn(len(base)).astype(np.float32)
    n = np.linalg.norm(v)
    return (v / n).tolist() if n > 0 else v.tolist()


@pytest.mark.pg
def test_pg_filtered_hnsw_iterative_scan_narrow_scope_recall():
    eng, factory = _pg_session_factory()
    tag = uuid.uuid4().hex[:8]
    tenant_id = None
    db = factory()
    try:
        t = Tenant(name=f"H7PG {tag}", slug=f"h7pg-{tag}", status="active")
        db.add(t)
        db.flush()
        tenant_id = t.id
        set_tenant_context(db, tenant_id)

        # Anchor query axis in dim 0
        q_axis = np.zeros(384, dtype=np.float32)
        q_axis[0] = 1.0
        q_axis = q_axis / np.linalg.norm(q_axis)

        # Populate 240 distractor chunks across 8 sources much closer to q_axis (noise=0.05)
        # AND 10 target chunks in a 9th narrow-scope source with slightly larger angle (noise=0.45)
        # so un-iterated pre-0.8 HNSW stops at ef_search=20 before reaching target source rows,
        # whereas iterative_scan='relaxed_order' keeps scanning HNSW graph to recover 100% of k=5!
        rng = np.random.RandomState(42)
        dist_srcs = []
        for si in range(8):
            s = Source(tenant_id=tenant_id, source_type="file", name=f"dist_{si}_{tag}.txt")
            db.add(s)
            db.flush()
            r = IndexRun(tenant_id=tenant_id, source_id=s.id, source_version=1, embed_model="sentence-transformers/all-MiniLM-L6-v2", embed_dim=384, chunk_size=400, chunk_overlap=50, chunk_count=30, status="completed")
            db.add(r)
            db.flush()
            for ci in range(30):
                db.add(Chunk(
                    tenant_id=tenant_id, index_run_id=r.id, source_id=s.id, chunk_index=ci,
                    content=f"distractor source {si} item {ci}", content_hash=f"d_{si}_{ci}",
                    token_estimate=5, embedding=_norm_vec(q_axis, noise=0.02, rng=rng),
                ))
            dist_srcs.append((s.id, r.id))

        target_src = Source(tenant_id=tenant_id, source_type="file", name=f"target_{tag}.txt")
        db.add(target_src)
        db.flush()
        target_run = IndexRun(tenant_id=tenant_id, source_id=target_src.id, source_version=1, embed_model="sentence-transformers/all-MiniLM-L6-v2", embed_dim=384, chunk_size=400, chunk_overlap=50, chunk_count=8, status="completed")
        db.add(target_run)
        db.flush()
        target_chunks = []
        for ci in range(8):
            # Target chunks span noise=0.35 -> still real cosine matches, ordered behind distractors in global HNSW
            vec = q_axis * (0.90 - 0.05 * ci) + np.eye(1, 384, ci + 10, dtype=np.float32)[0] * (0.35 + 0.06 * ci)
            vec = (vec / np.linalg.norm(vec)).tolist()
            ch = Chunk(
                tenant_id=tenant_id, index_run_id=target_run.id, source_id=target_src.id, chunk_index=ci,
                content=f"narrow target policy chunk {ci}", content_hash=f"t_{ci}",
                token_estimate=6, embedding=vec,
            )
            db.add(ch)
            target_chunks.append((ch, vec))
        db.commit()

        class _StaticQEmbedder(FakeEmbedder):
            def embed_query(self, _text: str):
                return q_axis.tolist()

        # Compute exact brute-force top-5 oracle inside target_src
        brute = sorted(
            [(float(np.dot(q_axis, np.array(vec, dtype=np.float32))), ch.id) for ch, vec in target_chunks],
            key=lambda x: (-x[0], x[1]),
        )
        oracle_top5 = [cid for _, cid in brute[:5]]

        # Execute filtered PG HNSW query with iterative_scan='relaxed_order'
        hnsw_hits, _, _ = retrieve_dense(
            db=db,
            question="policy lookup",
            source_ids=[target_src.id],
            top_k=5,
            embedder=_StaticQEmbedder(dim=384, model_name="sentence-transformers/all-MiniLM-L6-v2"),
            infra_config=InfraConfig(iterative_scan="relaxed_order", hnsw_ef_search=40),
        )
        returned_ids = [h["chunk_id"] for h in hnsw_hits]
        recall_at_5 = len(set(returned_ids) & set(oracle_top5)) / 5.0
        assert len(hnsw_hits) == 5
        assert recall_at_5 == 1.0, f"Expected 100% recall vs brute force, got {returned_ids} vs {oracle_top5}"
    finally:
        if tenant_id is not None:
            try:
                db.rollback()
                set_tenant_context(db, tenant_id)
                db.execute(text("DELETE FROM chunk_embeddings WHERE tenant_id = :tid"), {"tid": tenant_id})
                db.execute(text("DELETE FROM chunks WHERE tenant_id = :tid"), {"tid": tenant_id})
                db.execute(text("DELETE FROM index_runs WHERE tenant_id = :tid"), {"tid": tenant_id})
                db.execute(text("DELETE FROM sources WHERE tenant_id = :tid"), {"tid": tenant_id})
                db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tenant_id})
                db.commit()
            except Exception:
                db.rollback()
        db.close()
        eng.dispose()


@pytest.mark.pg
def test_pg_fts_immediate_consistency_hinglish_and_rls_chunk_embeddings():
    eng, factory = _pg_session_factory()
    tag = uuid.uuid4().hex[:8]
    tid_a = tid_b = None
    db = factory()
    try:
        ta = Tenant(name=f"FTS A {tag}", slug=f"ftsa-{tag}", status="active")
        tb = Tenant(name=f"FTS B {tag}", slug=f"ftsb-{tag}", status="active")
        db.add_all([ta, tb])
        db.flush()
        tid_a, tid_b = ta.id, tb.id

        set_tenant_context(db, tid_a)
        src = Source(tenant_id=tid_a, source_type="file", name=f"fts_{tag}.txt")
        db.add(src)
        db.flush()
        run_v1 = IndexRun(tenant_id=tid_a, source_id=src.id, source_version=1, embed_model="sentence-transformers/all-MiniLM-L6-v2", embed_dim=384, chunk_size=400, chunk_overlap=50, chunk_count=1, status="completed")
        db.add(run_v1)
        db.flush()
        c_v1 = Chunk(
            tenant_id=tid_a, index_run_id=run_v1.id, source_id=src.id, chunk_index=0,
            content="Employee E-1007 gets 24 days छुट्टी per year.", content_hash="v1h", token_estimate=10,
            embedding=[0.01] * 384, source_version=1,
        )
        db.add(c_v1)
        db.commit()

        pg_fts = PostgresFTSRetriever()
        # Matches identifier E-1007 and Devanagari token छुट्टी immediately via PG GIN content_tsv
        res_id = pg_fts.retrieve(db, "What is E-1007 policy?", [run_v1.id], top_k=5)
        assert len(res_id) == 1 and res_id[0]["chunk_id"] == c_v1.id
        res_hi = pg_fts.retrieve(db, "छुट्टी कितने दिन मिलती है?", [run_v1.id], top_k=5)
        assert len(res_hi) == 1 and res_hi[0]["chunk_id"] == c_v1.id

        # Update SourceVersion v2: immediately visible transactionally with zero stale hits
        run_v2 = IndexRun(tenant_id=tid_a, source_id=src.id, source_version=2, embed_model="sentence-transformers/all-MiniLM-L6-v2", embed_dim=384, chunk_size=400, chunk_overlap=50, chunk_count=1, status="completed")
        db.add(run_v2)
        db.flush()
        c_v2 = Chunk(
            tenant_id=tid_a, index_run_id=run_v2.id, source_id=src.id, chunk_index=0,
            content="Employee E-1007 revised leave allocation is 30 days छुट्टी.", content_hash="v2h", token_estimate=10,
            embedding=[0.02] * 384, source_version=2,
        )
        db.add(c_v2)
        db.commit()

        res_v2 = pg_fts.retrieve(db, "revised 30 days E-1007", [run_v2.id], top_k=5)
        assert len(res_v2) == 1 and res_v2[0]["chunk_id"] == c_v2.id
        assert pg_fts.retrieve(db, "24", [run_v2.id], top_k=5) == []

        # Re-embed into PG chunk_embeddings + verify partial HNSW index created + RLS isolation for Tenant B
        re = reembed_source_for_model(
            db, source_id=src.id, embed_model="intfloat/multilingual-e5-small",
            tenant_id=tid_a, embedder=FakeEmbedder(dim=384, model_name="intfloat/multilingual-e5-small"),
            activate=True, index_run_ids=[run_v2.id],
        )
        assert re["index_name"] and re["index_name"].startswith("ix_ce_hnsw_")
        idx_exists = db.execute(
            text("SELECT 1 FROM pg_indexes WHERE tablename='chunk_embeddings' AND indexname=:n"),
            {"n": re["index_name"]},
        ).scalar()
        assert idx_exists == 1

        # Verify Tenant B cannot see Tenant A's chunk_embeddings under NOBYPASSRLS role locus_app
        app_eng = create_engine(eng.url, pool_size=1, max_overflow=0)
        @event.listens_for(app_eng, "connect")
        def _role(dbapi_c, _r):
            cur = dbapi_c.cursor()
            cur.execute("SET ROLE locus_app")
            cur.close()
        db_b = sessionmaker(bind=app_eng)()
        try:
            set_tenant_context(db_b, tid_b)
            leaked = db_b.query(ChunkEmbedding).filter(ChunkEmbedding.source_id == src.id).count()
            assert leaked == 0
        finally:
            db_b.close()
            app_eng.dispose()
    finally:
        for tid in [tid_a, tid_b]:
            if tid is not None:
                try:
                    db.rollback()
                    set_tenant_context(db, tid)
                    db.execute(text("DELETE FROM chunk_embeddings WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM chunks WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM index_runs WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM sources WHERE tenant_id = :tid"), {"tid": tid})
                    db.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tid})
                    db.commit()
                except Exception:
                    db.rollback()
        db.close()
        eng.dispose()
