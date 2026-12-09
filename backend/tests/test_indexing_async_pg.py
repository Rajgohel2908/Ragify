"""
PostgreSQL RLS & connection-pool tests for async indexing and /rows (local ragstudio_test only).

Runs as the NOBYPASSRLS role `locus_app` on a single-connection pool (pool_size=1, max_overflow=0)
so Tenant A and Tenant B execute sequentially on the exact same backend PostgreSQL connection.
"""
import time
import types
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from auth.dependencies import get_current_auth
from db import Chunk, Document, IndexRun, Source, SourceVersion, get_db
from db_test_guard import require_test_database_url
from indexing import embedder as emb
from routers import cleaning as cleaning_router_mod
from routers import indexing as indexing_router_mod

pytestmark = pytest.mark.pg

INDEX_TABLES = ("sources", "source_versions", "documents", "index_runs", "chunks")


@pytest.fixture(scope="module")
def owner_engine():
    engine = create_engine(require_test_database_url(), pool_pre_ping=True)
    with engine.connect() as c:
        role = c.execute(text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")).fetchone()
        if role is None or role[0]:
            pytest.fail("SECURITY PREREQUISITE: role 'locus_app' must exist without BYPASSRLS.")
        rows = c.execute(
            text("SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = ANY(:t)"),
            {"t": list(INDEX_TABLES)},
        ).fetchall()
        missing = set(INDEX_TABLES) - {r[0] for r in rows if r[1] and r[2]}
        if missing:
            pytest.fail(f"SECURITY PREREQUISITE: RLS not enabled+forced on {sorted(missing)}.")
    yield engine
    engine.dispose()


@pytest.fixture
def app_sessions(owner_engine, monkeypatch):
    engine = create_engine(owner_engine.url, pool_size=1, max_overflow=0)

    @event.listens_for(engine, "connect")
    def _as_app_role(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("SET ROLE locus_app")
        cur.close()

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(indexing_router_mod, "_get_session_factory", lambda: factory)
    yield factory
    engine.dispose()


@pytest.fixture
def fake_embedder():
    prev = emb._embedder_instance
    emb.set_embedder(emb.FakeEmbedder(dim=384))
    yield
    emb._embedder_instance = prev


@pytest.fixture
def tenants(owner_engine):
    tag = uuid.uuid4().hex[:8]
    with owner_engine.begin() as c:
        ids = [
            c.execute(
                text(
                    "INSERT INTO tenants (name, slug, plan, status, limits, created_at) "
                    "VALUES (:n, :s, 'free', 'active', '{}'::jsonb, NOW()) RETURNING id"
                ),
                {"n": f"AsyncPg {label} {tag}", "s": f"asyncpg-{label}-{tag}"},
            ).scalar()
            for label in ("a", "b")
        ]
    yield types.SimpleNamespace(a=ids[0], b=ids[1])
    with owner_engine.begin() as c:
        for table in ("chunks", "index_runs", "documents", "source_versions", "sources"):
            c.execute(text(f"DELETE FROM {table} WHERE tenant_id = ANY(:t)"), {"t": ids})
        c.execute(text("DELETE FROM tenants WHERE id = ANY(:t)"), {"t": ids})


def _seed(owner_engine, tenant_id: int, name: str) -> int:
    S = sessionmaker(bind=owner_engine)
    s = S()
    try:
        src = Source(tenant_id=tenant_id, source_type="file", name=name)
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=tenant_id, source_id=src.id, version_no=1))
        s.add(
            Document(
                tenant_id=tenant_id,
                source_id=src.id,
                modality="text",
                title=name,
                page_number=1,
                version_no=1,
                status="active",
                content="\n\n".join(f"Tenant {tenant_id} paragraph {i}. " * 10 for i in range(4)),
            )
        )
        s.commit()
        return src.id
    finally:
        s.close()


def _client(app_sessions, tenant_id) -> TestClient:
    app = FastAPI()
    app.include_router(indexing_router_mod.router)
    app.include_router(cleaning_router_mod.router)

    app.dependency_overrides[get_current_auth] = lambda: types.SimpleNamespace(
        tenant_id=tenant_id, role="owner", user_id=1, is_platform_admin=False
    )

    def override_db():
        d = app_sessions()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app, raise_server_exceptions=False)


def _poll(client: TestClient, run_id: int) -> dict:
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        r = client.get(f"/index-runs/{run_id}")
        assert r.status_code == 200
        if r.json()["status"] in ("completed", "failed"):
            return r.json()
        time.sleep(0.05)
    raise AssertionError(f"Run {run_id} did not finish")


def test_async_indexing_and_rows_rls_on_shared_connection(owner_engine, app_sessions, tenants, fake_embedder):
    src_a = _seed(owner_engine, tenants.a, "a.txt")
    src_b = _seed(owner_engine, tenants.b, "b.txt")

    c_a = _client(app_sessions, tenants.a)
    c_b = _client(app_sessions, tenants.b)

    # Tenant A indexes on pool_size=1 locus_app connection
    ra = c_a.post(f"/sources/{src_a}/index", json={})
    assert ra.status_code == 202
    fa = _poll(c_a, ra.json()["id"])
    assert fa["status"] == "completed" and fa["chunk_count"] > 0

    # Tenant B immediately follows on the same connection
    rb = c_b.post(f"/sources/{src_b}/index", json={})
    assert rb.status_code == 202
    fb = _poll(c_b, rb.json()["id"])
    assert fb["status"] == "completed" and fb["chunk_count"] > 0

    # Cross-tenant rejections
    assert c_b.post(f"/sources/{src_a}/index", json={}).status_code == 404
    assert c_b.get(f"/index-runs/{fa['id']}").status_code == 404
    assert c_b.get(f"/sources/{src_a}/rows?version=1").status_code == 404

    # Missing tenant fails closed
    c_none = _client(app_sessions, None)
    assert c_none.post(f"/sources/{src_a}/index", json={}).status_code == 403
    assert c_none.get(f"/sources/{src_a}/rows?version=1").status_code == 403
