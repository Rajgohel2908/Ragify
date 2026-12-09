"""
POST /sources/index-unindexed on PostgreSQL (local ragstudio_test only).

The indexing code path runs as the NOBYPASSRLS role `locus_app` on an engine with
pool_size=1, so every transaction of a request reuses ONE backend connection:
  * perform_indexing commits several times per source; the chunk INSERTs after those
    commits only pass the RLS WITH CHECK policy if locus.tenant_id was re-applied;
  * a tenant leaking from one request into the next would show up on that connection.
Seeding, assertions and cleanup use the owner connection (bypasses RLS) so they see
every tenant's rows.

Missing security prerequisites fail the run; they are never skipped.
"""

import types
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from db import Chunk, Document, IndexRun, Source, SourceVersion
from db_test_guard import require_test_database_url
from indexing import embedder as emb
from routers.indexing import INTERRUPTED_RUN_ERROR, STALE_RUN_AFTER
from routers.sources import index_unindexed_sources

pytestmark = pytest.mark.pg

INDEX_TABLES = ("sources", "source_versions", "documents", "index_runs", "chunks")


# ─────────────────────────────────────────────────────────────────────────────
# Engines and prerequisites
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def owner_engine():
    engine = create_engine(require_test_database_url(), pool_pre_ping=True)
    with engine.connect() as c:
        role = c.execute(text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")).fetchone()
        if role is None or role[0]:
            pytest.fail("SECURITY PREREQUISITE: role 'locus_app' must exist without BYPASSRLS "
                        "(run scripts/setup_test_db.py).")
        rows = c.execute(text(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = ANY(:t)"), {"t": list(INDEX_TABLES)}).fetchall()
        missing = set(INDEX_TABLES) - {r[0] for r in rows if r[1] and r[2]}
        if missing:
            pytest.fail(f"SECURITY PREREQUISITE: RLS not enabled+forced on {sorted(missing)}.")
        for table in ("index_runs", "chunks"):
            n = c.execute(text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": table}).scalar()
            if not n:
                pytest.fail(f"SECURITY PREREQUISITE: no RLS policy on {table}.")
    yield engine
    engine.dispose()


@pytest.fixture
def app_sessions(owner_engine):
    """Sessions running as locus_app, all on the same single backend connection."""
    engine = create_engine(owner_engine.url, pool_size=1, max_overflow=0)

    @event.listens_for(engine, "connect")
    def _as_app_role(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("SET ROLE locus_app")
        cur.close()

    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)
    engine.dispose()


@pytest.fixture
def fake_embedder():
    previous = emb._embedder_instance
    emb.set_embedder(emb.FakeEmbedder(dim=384))
    yield
    emb._embedder_instance = previous


@pytest.fixture
def tenants(owner_engine):
    tag = uuid.uuid4().hex[:8]
    with owner_engine.begin() as c:
        ids = [c.execute(text(
            "INSERT INTO tenants (name, slug, plan, status, limits, created_at) "
            "VALUES (:n, :s, 'free', 'active', '{}'::jsonb, NOW()) RETURNING id"),
            {"n": f"IdxPg {label} {tag}", "s": f"idxpg-{label}-{tag}"}).scalar()
            for label in ("a", "b")]
    yield types.SimpleNamespace(a=ids[0], b=ids[1])
    with owner_engine.begin() as c:
        for table in ("chunks", "index_runs", "documents", "source_versions", "space_sources", "sources"):
            c.execute(text(f"DELETE FROM {table} WHERE tenant_id = ANY(:t)"), {"t": ids})
        c.execute(text("DELETE FROM tenants WHERE id = ANY(:t)"), {"t": ids})


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _seed(owner_engine, tenant_id, name, pages=1):
    S = sessionmaker(bind=owner_engine)
    s = S()
    try:
        src = Source(tenant_id=tenant_id, source_type="file", name=name)
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=tenant_id, source_id=src.id, version_no=1))
        for p in range(pages):
            s.add(Document(
                tenant_id=tenant_id, source_id=src.id, modality="text", title=name,
                page_number=p + 1, version_no=1, status="active",
                content="\n\n".join(f"Synthetic paragraph {p}-{i}. " * 10 for i in range(3)),
            ))
        s.commit()
        return src.id
    finally:
        s.close()


def _index(app_sessions, tenant_id):
    s = app_sessions()
    try:
        return index_unindexed_sources(auth=types.SimpleNamespace(tenant_id=tenant_id, role="owner"), db=s)
    finally:
        s.close()


def _runs(owner_engine, tenant_ids):
    with owner_engine.connect() as c:
        return c.execute(text(
            "SELECT source_id, tenant_id, status, chunk_count, id FROM index_runs "
            "WHERE tenant_id = ANY(:t) ORDER BY id"), {"t": list(tenant_ids)}).fetchall()


def _chunk_count(owner_engine, where, params):
    with owner_engine.connect() as c:
        return c.execute(text(f"SELECT count(*) FROM chunks WHERE {where}"), params).scalar()


class _FailOnCall(emb.FakeEmbedder):
    """Raises on the Nth embed_documents call (provider failure)."""

    def __init__(self, n):
        super().__init__(384)
        self.n, self.calls = n, 0

    def embed_documents(self, texts):
        self.calls += 1
        if self.calls == self.n:
            raise RuntimeError("simulated embedding provider failure")
        return super().embed_documents(texts)


class _WrongDimOnCall(emb.FakeEmbedder):
    """Returns 383-dim vectors on the Nth call: pgvector rejects them at INSERT (real DB error)."""

    def __init__(self, n):
        super().__init__(384)
        self.n, self.calls = n, 0

    def embed_documents(self, texts):
        self.calls += 1
        vecs = super().embed_documents(texts)
        return [v[:-1] for v in vecs] if self.calls == self.n else vecs


# ─────────────────────────────────────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────────────────────────────────────

def test_tenant_context_survives_commits(app_sessions, owner_engine, tenants, fake_embedder):
    """GUC is re-applied after each commit; RLS WITH CHECK accepts post-commit chunk inserts."""
    _seed(owner_engine, tenants.a, "a1.txt")
    _seed(owner_engine, tenants.a, "a2.pdf", pages=3)

    s = app_sessions()
    try:
        from db import set_tenant_context
        set_tenant_context(s, tenants.a)
        pid = s.execute(text("SELECT pg_backend_pid()")).scalar()
        for _ in range(3):
            s.commit()
            assert s.execute(text("SELECT current_setting('locus.tenant_id', true)")).scalar() == str(tenants.a)
            assert s.execute(text("SELECT pg_backend_pid()")).scalar() == pid
            assert s.execute(text("SELECT current_user")).scalar() == "locus_app"
    finally:
        s.close()

    result = _index(app_sessions, tenants.a)

    assert result["indexed_count"] == 2 and result["failed_count"] == 0, result
    runs = _runs(owner_engine, [tenants.a, tenants.b])
    assert [r.status for r in runs] == ["completed", "completed"]
    assert all(r.tenant_id == tenants.a and r.chunk_count > 0 for r in runs)
    assert _chunk_count(owner_engine, "tenant_id = :t", {"t": tenants.a}) == sum(r.chunk_count for r in runs)


def test_http_status_two_sources(app_sessions, owner_engine, tenants, fake_embedder):
    """The production request shape: two unindexed sources -> HTTP 200, not 500."""
    _seed(owner_engine, tenants.a, "doc.txt")
    _seed(owner_engine, tenants.a, "doc.pdf", pages=2)
    app = FastAPI()

    def get_db():
        s = app_sessions()
        try:
            yield s
        finally:
            s.close()

    @app.post("/sources/index-unindexed")
    def route(db=Depends(get_db)):
        return index_unindexed_sources(auth=types.SimpleNamespace(tenant_id=tenants.a, role="owner"), db=db)

    r = TestClient(app, raise_server_exceptions=False).post("/sources/index-unindexed")
    assert r.status_code == 200, r.status_code
    assert r.json()["indexed_count"] == 2


def test_tenant_isolation_across_batches(app_sessions, owner_engine, tenants, fake_embedder):
    a1 = _seed(owner_engine, tenants.a, "a1.txt")
    a2 = _seed(owner_engine, tenants.a, "a2.txt")
    b1 = _seed(owner_engine, tenants.b, "b1.txt")
    b2 = _seed(owner_engine, tenants.b, "b2.txt")

    res_a = _index(app_sessions, tenants.a)
    assert res_a["indexed_count"] == 2
    runs = _runs(owner_engine, [tenants.a, tenants.b])
    assert {(r.source_id, r.tenant_id) for r in runs} == {(a1, tenants.a), (a2, tenants.a)}

    # Same pooled connection, next request for tenant B: nothing of A is touched or visible.
    res_b = _index(app_sessions, tenants.b)
    assert res_b["indexed_count"] == 2
    assert {s["source_id"] for s in res_b["indexed_sources"]} == {b1, b2}
    runs = _runs(owner_engine, [tenants.a, tenants.b])
    assert {(r.source_id, r.tenant_id) for r in runs} == {
        (a1, tenants.a), (a2, tenants.a), (b1, tenants.b), (b2, tenants.b)}
    assert _chunk_count(owner_engine, "tenant_id = :t AND source_id = ANY(:s)",
                        {"t": tenants.b, "s": [a1, a2]}) == 0

    # Database layer on its own (no ORM guard): locus_app bound to B sees no A chunks.
    s = app_sessions()
    try:
        s.execute(text("SELECT set_config('locus.tenant_id', :t, true)"), {"t": str(tenants.b)})
        assert s.execute(text("SELECT count(*) FROM chunks WHERE source_id = ANY(:s)"),
                         {"s": [a1, a2]}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM chunks WHERE source_id = ANY(:s)"),
                         {"s": [b1, b2]}).scalar() > 0
        s.rollback()
    finally:
        s.close()

    # Re-running for A is idempotent.
    assert _index(app_sessions, tenants.a)["indexed_count"] == 0


def test_failed_source_does_not_block_batch(app_sessions, owner_engine, tenants):
    _seed(owner_engine, tenants.a, "one.txt")
    _seed(owner_engine, tenants.a, "two.txt")
    previous = emb._embedder_instance
    emb.set_embedder(_FailOnCall(1))
    try:
        result = _index(app_sessions, tenants.a)
    finally:
        emb._embedder_instance = previous

    assert result["indexed_count"] == 1 and result["failed_count"] == 1
    assert result["errors"][0]["error"].startswith("Indexing failed. Reference: ")
    assert "simulated" not in str(result)
    statuses = sorted(r.status for r in _runs(owner_engine, [tenants.a]))
    assert statuses == ["completed", "failed"]


def test_real_db_error_rolls_back_chunks_and_session(app_sessions, owner_engine, tenants):
    """pgvector rejects the first source's chunks; no partial chunks remain, next source indexes."""
    _seed(owner_engine, tenants.a, "bad.txt", pages=2)
    _seed(owner_engine, tenants.a, "good.txt")
    previous = emb._embedder_instance
    emb.set_embedder(_WrongDimOnCall(1))
    try:
        result = _index(app_sessions, tenants.a)
    finally:
        emb._embedder_instance = previous

    assert result["indexed_count"] == 1 and result["failed_count"] == 1, result
    runs = _runs(owner_engine, [tenants.a])
    failed = [r for r in runs if r.status == "failed"]
    assert len(failed) == 1
    assert _chunk_count(owner_engine, "index_run_id = :r", {"r": failed[0].id}) == 0
    assert not [r for r in runs if r.status == "running"]


def test_retry_after_interrupted_indexing(app_sessions, owner_engine, tenants, fake_embedder):
    """A run left 'running' by a killed process is failed, its partial chunks dropped, and the source indexes."""
    sid = _seed(owner_engine, tenants.a, "one.txt")
    with owner_engine.begin() as c:
        stale_id = c.execute(text(
            "INSERT INTO index_runs (tenant_id, source_id, source_version, embed_model, embed_dim, "
            "chunk_size, chunk_overlap, chunk_count, status, created_at) "
            "VALUES (:t, :s, 1, 'm', 384, 800, 120, 0, 'running', :ts) RETURNING id"),
            {"t": tenants.a, "s": sid,
             "ts": datetime.utcnow() - STALE_RUN_AFTER - timedelta(minutes=1)}).scalar()
        c.execute(text(
            "INSERT INTO chunks (tenant_id, index_run_id, source_id, chunk_index, content, "
            "content_hash, token_estimate, metadata) VALUES (:t, :r, :s, 0, 'partial', 'h', 1, '{}'::jsonb)"),
            {"t": tenants.a, "r": stale_id, "s": sid})

    result = _index(app_sessions, tenants.a)

    assert result["indexed_count"] == 1, result
    with owner_engine.connect() as c:
        status, error = c.execute(text("SELECT status, error FROM index_runs WHERE id = :r"),
                                  {"r": stale_id}).fetchone()
    assert status == "failed" and error == INTERRUPTED_RUN_ERROR
    assert _chunk_count(owner_engine, "index_run_id = :r", {"r": stale_id}) == 0
    assert [r.status for r in _runs(owner_engine, [tenants.a])].count("completed") == 1


def test_run_reaped_mid_job_cannot_complete_pg(app_sessions, owner_engine, tenants):
    """Another connection fails the run while the job embeds: the job's compare-and-set
    completion matches no row, its chunks roll back, and the run keeps the reaper's status."""
    sid = _seed(owner_engine, tenants.a, "one.txt", pages=2)

    class _ReapDuringEmbed(emb.FakeEmbedder):
        def embed_documents(self, texts):
            with owner_engine.begin() as c:
                c.execute(text(
                    "UPDATE index_runs SET status = 'failed', error = :e "
                    "WHERE source_id = :s AND status = 'running'"),
                    {"e": INTERRUPTED_RUN_ERROR, "s": sid})
            return super().embed_documents(texts)

    previous = emb._embedder_instance
    emb.set_embedder(_ReapDuringEmbed(384))
    try:
        result = _index(app_sessions, tenants.a)
    finally:
        emb._embedder_instance = previous

    assert result["indexed_count"] == 0 and result["failed_count"] == 1, result
    with owner_engine.connect() as c:
        rows = c.execute(text("SELECT status, error FROM index_runs WHERE source_id = :s"),
                         {"s": sid}).fetchall()
    assert [(r.status, r.error) for r in rows] == [("failed", INTERRUPTED_RUN_ERROR)]
    assert _chunk_count(owner_engine, "source_id = :s", {"s": sid}) == 0
