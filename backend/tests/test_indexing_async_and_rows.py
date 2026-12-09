"""
Regression tests for:
  1. Async bounded-batch indexing (POST /sources/{id}/index -> 202, GET /index-runs/{id} polling)
  2. Bounded batching, TXT/PDF/multi-doc/large-doc indexing, re-indexing, retry after failure
  3. DB failure & rollback, embedding failure, tenant isolation, missing tenant, cross-tenant IDs
  4. Rows endpoint (GET /sources/{id}/rows) contract, empty state, version & status filters, tenant isolation
"""
import time
import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session as _OrmSession, sessionmaker
from sqlalchemy.pool import StaticPool

from auth.dependencies import get_current_auth
from db import Base, Chunk, Document, IndexRun, Record, Source, SourceVersion, get_db
from indexing.embedder import FakeEmbedder, set_embedder
from routers import cleaning as cleaning_router_mod
from routers import indexing as indexing_router_mod


class _RecordingEmbedder(FakeEmbedder):
    """Records batch sizes passed to embed_documents."""

    def __init__(self, fail_on_call: int = 0):
        super().__init__(384)
        self.batch_sizes = []
        self.fail_on_call = fail_on_call

    def embed_documents(self, texts):
        self.batch_sizes.append(len(texts))
        if self.fail_on_call and len(self.batch_sizes) == self.fail_on_call:
            raise RuntimeError("simulated embedding provider failure: secret-detail")
        return super().embed_documents(texts)


@pytest.fixture
def session_factory(monkeypatch, tmp_path):
    db_file = tmp_path / "test_async_idx.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(indexing_router_mod, "_get_session_factory", lambda: factory)
    set_embedder(FakeEmbedder(384))
    yield factory
    for _ in range(100):
        with indexing_router_mod._ACTIVE_RUNS_LOCK:
            if not indexing_router_mod._ACTIVE_RUN_IDS:
                break
        time.sleep(0.02)
    engine.dispose()


def _make_client(session_factory, tenant_id, role="owner") -> TestClient:
    app = FastAPI()
    app.include_router(indexing_router_mod.router)
    app.include_router(cleaning_router_mod.router)

    def override_auth():
        return types.SimpleNamespace(tenant_id=tenant_id, role=role, user_id=1, is_platform_admin=False)

    def override_db():
        d = session_factory()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_current_auth] = override_auth
    app.dependency_overrides[get_db] = override_db
    return TestClient(app, raise_server_exceptions=False)


def _seed_doc_source(
    session_factory,
    tenant_id: int,
    name: str = "doc.txt",
    pages: int = 1,
    paragraphs_per_page: int = 3,
    version_no: int = 1,
) -> int:
    s = session_factory()
    try:
        src = Source(tenant_id=tenant_id, source_type="file", name=name)
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=tenant_id, source_id=src.id, version_no=version_no))
        for p in range(pages):
            content = "\n\n".join(
                f"Tenant {tenant_id} {name} page {p} paragraph {i}. " * 10
                for i in range(paragraphs_per_page)
            )
            s.add(
                Document(
                    tenant_id=tenant_id,
                    source_id=src.id,
                    modality="pdf" if name.endswith(".pdf") else "text",
                    title=name,
                    page_number=p + 1,
                    version_no=version_no,
                    status="active",
                    content=content,
                )
            )
        s.commit()
        return src.id
    finally:
        s.close()


def _seed_record_source(session_factory, tenant_id: int, name: str = "data.csv") -> int:
    s = session_factory()
    try:
        src = Source(tenant_id=tenant_id, source_type="file", name=name)
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=tenant_id, source_id=src.id, version_no=1))
        s.add(Record(tenant_id=tenant_id, source_id=src.id, row_index=0, version_no=1, status="active", data={"col": "a"}))
        s.add(Record(tenant_id=tenant_id, source_id=src.id, row_index=1, version_no=1, status="quarantined", data={"col": "b"}, metadata_={"quarantine_reason": "missing value"}))
        s.add(Record(tenant_id=tenant_id, source_id=src.id, row_index=2, version_no=1, status="excluded", data={"col": "c"}, metadata_={"exclude_reason": "duplicate"}))
        s.commit()
        return src.id
    finally:
        s.close()


def _poll_until_done(client: TestClient, run_id: int, timeout: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/index-runs/{run_id}")
        assert r.status_code == 200, r.text
        data = r.json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"IndexRun {run_id} did not finish within {timeout}s")


# ── Async Indexing & Bounded Batches ──────────────────────────────────────────

def test_async_index_small_txt_returns_202_and_completes(session_factory):
    sid = _seed_doc_source(session_factory, 1, "notes.txt", pages=1)
    c = _make_client(session_factory, 1)

    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202, r.text
    run = r.json()
    assert run["source_id"] == sid
    assert run["status"] in ("running", "completed")

    final = _poll_until_done(c, run["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] > 0
    assert final["error"] is None


def test_async_index_pdf_and_multiple_documents(session_factory):
    sid = _seed_doc_source(session_factory, 1, "manual.pdf", pages=4, paragraphs_per_page=3)
    c = _make_client(session_factory, 1)

    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll_until_done(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] >= 4


def test_large_document_uses_bounded_batches(session_factory):
    emb = _RecordingEmbedder()
    set_embedder(emb)
    # 10 pages * 10 paragraphs = 100 chunks -> bounded by INDEX_BATCH_SIZE
    sid = _seed_doc_source(session_factory, 1, "large.pdf", pages=10, paragraphs_per_page=10)
    c = _make_client(session_factory, 1)

    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll_until_done(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] == 100
    expected_batches = (100 + indexing_router_mod.INDEX_BATCH_SIZE - 1) // indexing_router_mod.INDEX_BATCH_SIZE
    assert len(emb.batch_sizes) == expected_batches
    assert all(b <= indexing_router_mod.INDEX_BATCH_SIZE for b in emb.batch_sizes)


def test_reindex_creates_new_run_and_preserves_history(session_factory):
    sid = _seed_doc_source(session_factory, 1, "reindex.txt", pages=1)
    c = _make_client(session_factory, 1)

    r1 = c.post(f"/sources/{sid}/index", json={})
    assert r1.status_code == 202
    f1 = _poll_until_done(c, r1.json()["id"])
    assert f1["status"] == "completed"

    r2 = c.post(f"/sources/{sid}/index", json={})
    assert r2.status_code == 202
    f2 = _poll_until_done(c, r2.json()["id"])
    assert f2["status"] == "completed"
    assert f2["id"] != f1["id"]

    runs = c.get(f"/sources/{sid}/index-runs").json()
    assert len(runs) == 2


def test_embedding_failure_marks_failed_and_retry_succeeds(session_factory):
    sid = _seed_doc_source(session_factory, 1, "retry.txt", pages=2, paragraphs_per_page=20)
    set_embedder(_RecordingEmbedder(fail_on_call=2))  # fail on 2nd batch!
    c = _make_client(session_factory, 1)

    r1 = c.post(f"/sources/{sid}/index", json={})
    assert r1.status_code == 202
    f1 = _poll_until_done(c, r1.json()["id"])
    assert f1["status"] == "failed"
    assert f1["error"].startswith("Indexing failed. Reference: ")
    assert "secret-detail" not in f1["error"]

    # Partial chunks from batch 1 must be deleted
    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.index_run_id == f1["id"]).count() == 0
    finally:
        s.close()

    # Retry with healthy embedder succeeds
    set_embedder(FakeEmbedder(384))
    r2 = c.post(f"/sources/{sid}/index", json={})
    assert r2.status_code == 202
    f2 = _poll_until_done(c, r2.json()["id"])
    assert f2["status"] == "completed"
    assert f2["chunk_count"] == 40


def test_db_failure_rolls_back_partial_chunks(session_factory):
    sid = _seed_doc_source(session_factory, 1, "dbfail.txt", pages=2, paragraphs_per_page=20)
    c = _make_client(session_factory, 1)

    calls = {"n": 0}

    def fail_second_chunk_flush(session, flush_context, instances):
        if any(isinstance(o, Chunk) for o in session.new):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("simulated db write error")

    event.listen(_OrmSession, "before_flush", fail_second_chunk_flush)
    try:
        r = c.post(f"/sources/{sid}/index", json={})
        assert r.status_code == 202
        final = _poll_until_done(c, r.json()["id"])
    finally:
        event.remove(_OrmSession, "before_flush", fail_second_chunk_flush)

    assert final["status"] == "failed"
    assert final["error"].startswith("Indexing failed. Reference: ")
    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.index_run_id == final["id"]).count() == 0
    finally:
        s.close()


# ── Tenant Isolation & Missing Context ────────────────────────────────────────

def test_tenant_a_then_tenant_b_same_engine_and_cross_tenant_blocked(session_factory):
    src_a = _seed_doc_source(session_factory, 1, "a.txt")
    src_b = _seed_doc_source(session_factory, 2, "b.txt")

    c_a = _make_client(session_factory, 1)
    c_b = _make_client(session_factory, 2)

    # Tenant A indexes its own source
    ra = c_a.post(f"/sources/{src_a}/index", json={})
    assert ra.status_code == 202
    fa = _poll_until_done(c_a, ra.json()["id"])
    assert fa["status"] == "completed"

    # Tenant B cannot index or poll Tenant A's source/run
    assert c_b.post(f"/sources/{src_a}/index", json={}).status_code == 404
    assert c_b.get(f"/index-runs/{fa['id']}").status_code == 404

    # Tenant B indexes its own source on the same DB
    rb = c_b.post(f"/sources/{src_b}/index", json={})
    assert rb.status_code == 202
    fb = _poll_until_done(c_b, rb.json()["id"])
    assert fb["status"] == "completed"

    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.tenant_id == 1, Chunk.source_id == src_b).count() == 0
        assert s.query(Chunk).filter(Chunk.tenant_id == 2, Chunk.source_id == src_a).count() == 0
    finally:
        s.close()


def test_missing_tenant_context_rejected(session_factory):
    sid = _seed_doc_source(session_factory, 1, "a.txt")
    c_no_tenant = _make_client(session_factory, None)
    assert c_no_tenant.post(f"/sources/{sid}/index", json={}).status_code == 403
    assert c_no_tenant.get(f"/sources/{sid}/rows").status_code == 403


# ── Rows Endpoint (/sources/{id}/rows) ────────────────────────────────────────

def test_rows_endpoint_existing_empty_filters_and_errors(session_factory):
    sid_rec = _seed_record_source(session_factory, 1, "rows.csv")
    sid_empty = _seed_doc_source(session_factory, 1, "empty.txt", pages=0)
    sid_other = _seed_record_source(session_factory, 2, "other.csv")
    c = _make_client(session_factory, 1)

    # Existing active records
    r_active = c.get(f"/sources/{sid_rec}/rows?version=1&status=active&limit=10")
    assert r_active.status_code == 200
    assert r_active.json()["total"] == 1
    assert len(r_active.json()["rows"]) == 1
    assert r_active.json()["rows"][0]["status"] == "active"

    # Quarantined & excluded status filters
    r_quar = c.get(f"/sources/{sid_rec}/rows?version=1&status=quarantined&limit=10")
    assert r_quar.status_code == 200
    assert r_quar.json()["total"] == 1
    assert r_quar.json()["rows"][0]["reason"] == "missing value"

    r_excl = c.get(f"/sources/{sid_rec}/rows?version=1&status=excluded&limit=10")
    assert r_excl.status_code == 200
    assert r_excl.json()["total"] == 1
    assert r_excl.json()["rows"][0]["reason"] == "duplicate"

    # Empty records returns 200 with total=0, rows=[] (never 404)
    r_empty = c.get(f"/sources/{sid_empty}/rows?version=1&status=active&limit=1")
    assert r_empty.status_code == 200
    assert r_empty.json()["total"] == 0
    assert r_empty.json()["rows"] == []

    # Invalid source -> 404
    assert c.get("/sources/99999/rows?version=1").status_code == 404

    # Cross-tenant source -> 404
    assert c.get(f"/sources/{sid_other}/rows?version=1").status_code == 404

    # Invalid version -> 404 (non-existent version) and 422 (< 1)
    assert c.get(f"/sources/{sid_rec}/rows?version=99").status_code == 404
    assert c.get(f"/sources/{sid_rec}/rows?version=0").status_code == 422


# ── Worker Lifecycle, Crash Recovery & Concurrency ────────────────────────────

def test_worker_uses_own_session_and_closes_on_success_failure_and_cancel(session_factory, monkeypatch):
    import threading
    sid = _seed_doc_source(session_factory, 1, "lifecycle.txt")
    opened = []
    closed = []
    original_factory = session_factory

    class _TrackedSession:
        def __init__(self):
            self._s = original_factory()
            self.thread_id = threading.get_ident()
            opened.append(self)

        def __getattr__(self, name):
            return getattr(self._s, name)

        def close(self):
            closed.append(self)
            return self._s.close()

    monkeypatch.setattr(indexing_router_mod, "_get_session_factory", lambda: _TrackedSession)
    c = _make_client(session_factory, 1)

    # 1. Success path
    r = c.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    final = _poll_until_done(c, r.json()["id"])
    assert final["status"] == "completed"
    assert len(opened) == 1 and len(closed) == 1
    assert opened[0].thread_id != threading.get_ident()

    # 2. BaseException cancellation path (e.g. CancelledError / KeyboardInterrupt)
    class _CancellingEmbedder(FakeEmbedder):
        def embed_documents(self, texts):
            raise BaseException("simulated worker cancellation")

    set_embedder(_CancellingEmbedder(384))
    r2 = c.post(f"/sources/{sid}/index", json={})
    assert r2.status_code == 202
    f2 = _poll_until_done(c, r2.json()["id"])
    assert f2["status"] == "failed"
    assert f2["error"].startswith("Indexing failed. Reference: ")
    assert len(opened) == 2 and len(closed) == 2


def test_render_restart_orphaned_run_is_recovered_and_retry_has_no_duplicates(session_factory):
    from datetime import datetime, timedelta
    sid = _seed_doc_source(session_factory, 1, "crash.txt", pages=2, paragraphs_per_page=3)
    s = session_factory()
    try:
        orphan = IndexRun(
            tenant_id=1,
            source_id=sid,
            source_version=1,
            embed_model="m",
            embed_dim=384,
            chunk_size=800,
            chunk_overlap=120,
            chunk_count=1,
            status="running",
            created_at=indexing_router_mod._PROCESS_STARTED_AT - timedelta(seconds=30),
        )
        s.add(orphan)
        s.commit()
        s.add(Chunk(
            tenant_id=1, index_run_id=orphan.id, source_id=sid, chunk_index=0,
            content="partial chunk", content_hash="h0", token_estimate=2, metadata_={},
        ))
        s.commit()
        orphan_id = orphan.id
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    # Polling the orphaned run immediately detects termination and cleans partial chunks
    poll = c.get(f"/index-runs/{orphan_id}")
    assert poll.status_code == 200
    assert poll.json()["status"] == "failed"
    assert poll.json()["error"] == indexing_router_mod.INTERRUPTED_RUN_ERROR

    # Retry creates a fresh run and leaves no duplicate chunks from the crashed run
    r = c.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    final = _poll_until_done(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] == 6

    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.index_run_id == orphan_id).count() == 0
        assert s.query(Chunk).filter(Chunk.index_run_id == final["id"]).count() == 6
    finally:
        s.close()


def test_simultaneous_indexing_requests_are_serialized(session_factory):
    import threading
    s1 = _seed_doc_source(session_factory, 1, "c1.txt", pages=2)
    s2 = _seed_doc_source(session_factory, 1, "c2.txt", pages=2)
    s3 = _seed_doc_source(session_factory, 1, "c3.txt", pages=2)

    state = {"active": 0, "max_active": 0, "lock": threading.Lock()}

    class _ConcurrencyProbeEmbedder(FakeEmbedder):
        def embed_documents(self, texts):
            with state["lock"]:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            time.sleep(0.05)
            try:
                return super().embed_documents(texts)
            finally:
                with state["lock"]:
                    state["active"] -= 1

    set_embedder(_ConcurrencyProbeEmbedder(384))
    c = _make_client(session_factory, 1)
    r1 = c.post(f"/sources/{s1}/index", json={})
    r2 = c.post(f"/sources/{s2}/index", json={})
    r3 = c.post(f"/sources/{s3}/index", json={})
    assert r1.status_code == 202 and r2.status_code == 202 and r3.status_code == 202

    for r in (r1, r2, r3):
        final = _poll_until_done(c, r.json()["id"])
        assert final["status"] == "completed"

    assert state["max_active"] == 1


def test_memory_instrumentation_logs_all_stages_without_leaking_content(session_factory, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="routers.indexing")

    secret_phrase = "CONFIDENTIAL_SECRET_DOCUMENT_TEXT_9911"
    s = session_factory()
    try:
        from db import Document, Source
        src = Source(tenant_id=1, source_type="file", name="mem_probe.txt")
        s.add(src)
        s.flush()
        s.add(Document(tenant_id=1, source_id=src.id, modality="text", title="p1", page_number=1, content=secret_phrase, status="active"))
        s.commit()
        sid = src.id
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll_until_done(c, r.json()["id"])
    assert final["status"] == "completed"

    mem_logs = [rec.message for rec in caplog.records if "Indexing memory [" in rec.message]
    stages_seen = {msg.split("stage=")[1].split(",")[0] for msg in mem_logs}
    for expected in (
        "worker_start",
        "before_load_embedder",
        "after_load_embedder",
        "chunk_generation",
        "before_embed_batch",
        "after_embed_batch",
        "db_persist",
        "worker_complete",
    ):
        assert expected in stages_seen, f"Missing memory stage {expected} in {stages_seen}"
    for msg in mem_logs:
        assert "rss_mb=" in msg
        assert secret_phrase not in msg

