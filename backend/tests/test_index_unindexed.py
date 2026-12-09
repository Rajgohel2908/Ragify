"""
Regression tests for POST /sources/index-unindexed (batch indexing).

Production symptom: the endpoint returned a plain-text 500 "Internal Server Error"
for every call. Root cause: a function-local `from db import set_tenant_context`
made the name local to index_unindexed_sources(), so the earlier call
`set_tenant_context(db, tenant_id)` raised UnboundLocalError before any work.

Runs on in-memory SQLite with a deterministic FakeEmbedder (no model, no network).
"""
import types

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db import Base, Chunk, Document, IndexRun, Source, SourceVersion
from indexing.embedder import FakeEmbedder, set_embedder
from routers.sources import index_unindexed_sources


class _FailingEmbedder(FakeEmbedder):
    """Fails on the Nth embed_documents call (1-based)."""

    def __init__(self, fail_on_call: int):
        super().__init__(384)
        self.calls = 0
        self.fail_on_call = fail_on_call

    def embed_documents(self, texts):
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise RuntimeError("simulated embedding provider failure")
        return super().embed_documents(texts)


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    set_embedder(FakeEmbedder(384))
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)
    engine.dispose()


def _seed(Session, tenant_id: int, name: str, pages: int = 1) -> int:
    s = Session()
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
    sid = src.id
    s.close()
    return sid


def _client(Session, tenant_id: int) -> TestClient:
    app = FastAPI()
    auth = types.SimpleNamespace(tenant_id=tenant_id, role="owner")

    def get_db():
        d = Session()
        try:
            yield d
        finally:
            d.close()

    @app.post("/sources/index-unindexed")
    def route(db=Depends(get_db)):
        return index_unindexed_sources(auth=auth, db=db)

    return TestClient(app, raise_server_exceptions=False)


def _runs(Session):
    s = Session()
    rows = [(r.source_id, r.tenant_id, r.status, r.chunk_count)
            for r in s.query(IndexRun).order_by(IndexRun.id)]
    s.close()
    return rows


def test_set_tenant_context_is_not_a_function_local_name():
    """
    Static regression guard: a function-local import of set_tenant_context anywhere in
    index_unindexed_sources() makes the name local to the whole function, so the call
    before it raises UnboundLocalError. The name must resolve to the module global.
    """
    code = index_unindexed_sources.__code__
    assert "set_tenant_context" not in code.co_varnames
    assert "set_tenant_context" in code.co_names


def test_endpoint_does_not_raise_unbound_local(session_factory):
    """Direct call: must not raise UnboundLocalError (the production 500)."""
    _seed(session_factory, 1, "only.txt")
    db = session_factory()
    try:
        result = index_unindexed_sources(
            auth=types.SimpleNamespace(tenant_id=1, role="owner"), db=db
        )
    finally:
        db.close()
    assert result["indexed_count"] == 1
    assert result["errors"] == []


def test_two_documents_index_together(session_factory):
    a = _seed(session_factory, 1, "small.txt")
    b = _seed(session_factory, 1, "small.pdf", pages=3)

    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["indexed_count"] == 2 and body["errors"] == []
    runs = _runs(session_factory)
    assert {(sid, st) for sid, _, st, _ in runs} == {(a, "completed"), (b, "completed")}
    assert all(cnt > 0 for *_, cnt in runs)


def test_second_call_is_idempotent(session_factory):
    _seed(session_factory, 1, "a.txt")
    c = _client(session_factory, 1)
    assert c.post("/sources/index-unindexed").json()["indexed_count"] == 1
    second = c.post("/sources/index-unindexed")
    assert second.status_code == 200
    assert second.json()["indexed_count"] == 0
    assert len(_runs(session_factory)) == 1


def test_tenant_isolation(session_factory):
    _seed(session_factory, 1, "tenant_a.txt")
    b = _seed(session_factory, 2, "tenant_b.txt")

    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200
    assert r.json()["indexed_count"] == 1
    runs = _runs(session_factory)
    assert all(tid == 1 for _, tid, _, _ in runs)
    assert b not in {sid for sid, *_ in runs}
    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.tenant_id == 2).count() == 0
    finally:
        s.close()


def test_embedding_failure_is_isolated_per_source(session_factory):
    a = _seed(session_factory, 1, "one.txt")
    b = _seed(session_factory, 1, "two.txt")
    set_embedder(_FailingEmbedder(fail_on_call=1))

    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200
    body = r.json()
    assert body["indexed_count"] == 1
    assert len(body["errors"]) == 1
    assert body["errors"][0]["error"].startswith("Indexing failed. Reference: ")
    assert "simulated" not in r.text  # raw exception text is never returned
    status = {sid: st for sid, _, st, _ in _runs(session_factory)}
    assert status == {a: "failed", b: "completed"}
    s = session_factory()
    try:
        failed_ids = [r.id for r in s.query(IndexRun).filter(IndexRun.status == "failed")]
        assert s.query(Chunk).filter(Chunk.index_run_id.in_(failed_ids)).count() == 0
    finally:
        s.close()


# ── Failure paths that must not leave 'running' runs or a broken session ──────

from datetime import datetime, timedelta

from sqlalchemy import event
from sqlalchemy.orm import Session as _OrmSession

from routers.indexing import INTERRUPTED_RUN_ERROR, STALE_RUN_AFTER


class _FailInsert:
    """before_flush hook that raises while a new instance of `cls` is pending."""

    def __init__(self, cls, times=1):
        self.cls, self.left = cls, times

    def __call__(self, session, flush_context, instances):
        if self.left > 0 and any(isinstance(o, self.cls) for o in session.new):
            self.left -= 1
            raise RuntimeError("simulated persistence failure")

    def __enter__(self):
        event.listen(_OrmSession, "before_flush", self)
        return self

    def __exit__(self, *exc):
        event.remove(_OrmSession, "before_flush", self)


def test_run_insert_failure_leaves_no_running_record(session_factory):
    """Failure before perform_indexing's inner handler: no orphan 'running' run."""
    a = _seed(session_factory, 1, "one.txt")
    b = _seed(session_factory, 1, "two.txt")

    with _FailInsert(IndexRun, times=1):
        r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200
    body = r.json()
    assert body["indexed_count"] == 1 and body["failed_count"] == 1
    assert {sid: st for sid, _, st, _ in _runs(session_factory)} == {b: "completed"}
    assert a not in {sid for sid, *_ in _runs(session_factory)}


def test_failure_marking_failure_still_returns_200(session_factory, monkeypatch):
    """Chunk insert fails, then marking the run failed also fails: no 500, next source indexes."""
    import routers.indexing as ri

    a = _seed(session_factory, 1, "one.txt")
    b = _seed(session_factory, 1, "two.txt")
    real_transition = ri._transition_run
    failures = {"left": 1}

    def flaky_transition(db, run_id, **values):
        if values.get("status") == "failed" and failures["left"]:
            failures["left"] -= 1
            raise RuntimeError("simulated persistence failure")
        return real_transition(db, run_id, **values)

    monkeypatch.setattr(ri, "_transition_run", flaky_transition)
    with _FailInsert(Chunk, times=1):
        r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200
    assert r.json()["failed_count"] == 1
    status = {sid: st for sid, _, st, _ in _runs(session_factory)}
    assert status[b] == "completed"
    assert status[a] == "running"  # cannot be marked here; reaped on a later attempt
    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.source_id == a).count() == 0
    finally:
        s.close()


def test_run_reaped_mid_job_cannot_complete(session_factory):
    """If the run leaves 'running' while embedding (e.g. reaped elsewhere), the job must not
    flip it to completed or leave chunks: completion is a compare-and-set."""
    sid = _seed(session_factory, 1, "one.txt")

    class _ReapDuringEmbed(FakeEmbedder):
        def embed_documents(self, texts):
            s = session_factory()
            try:
                run = s.query(IndexRun).filter(IndexRun.source_id == sid, IndexRun.status == "running").one()
                run.status, run.error = "failed", INTERRUPTED_RUN_ERROR
                s.commit()
            finally:
                s.close()
            return super().embed_documents(texts)

    set_embedder(_ReapDuringEmbed(384))
    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200
    assert r.json()["indexed_count"] == 0 and r.json()["failed_count"] == 1
    s = session_factory()
    try:
        runs = s.query(IndexRun).filter(IndexRun.source_id == sid).all()
        assert [(x.status, x.error) for x in runs] == [("failed", INTERRUPTED_RUN_ERROR)]
        assert s.query(Chunk).filter(Chunk.source_id == sid).count() == 0
    finally:
        s.close()


def test_run_over_max_duration_refuses_to_complete(session_factory, monkeypatch):
    import routers.indexing as ri

    sid = _seed(session_factory, 1, "one.txt")
    monkeypatch.setattr(ri, "MAX_RUN_DURATION", timedelta(seconds=-1))
    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200 and r.json()["failed_count"] == 1
    assert [st for s_id, _, st, _ in _runs(session_factory) if s_id == sid] == ["failed"]
    s = session_factory()
    try:
        assert s.query(Chunk).filter(Chunk.source_id == sid).count() == 0
    finally:
        s.close()


def test_stale_cutoff_exceeds_max_run_duration():
    """The reaper may only touch runs that can no longer complete."""
    import routers.indexing as ri
    assert ri.STALE_RUN_AFTER > ri.MAX_RUN_DURATION


def test_stale_running_run_is_reaped_on_retry(session_factory):
    """A run left 'running' by a killed process is failed (and its chunks dropped) on retry."""
    sid = _seed(session_factory, 1, "one.txt")
    s = session_factory()
    stale = IndexRun(
        tenant_id=1, source_id=sid, source_version=1, embed_model="m", embed_dim=384,
        chunk_size=800, chunk_overlap=120, chunk_count=0, status="running",
        created_at=datetime.utcnow() - STALE_RUN_AFTER - timedelta(minutes=1),
    )
    s.add(stale)
    s.commit()
    s.add(Chunk(tenant_id=1, index_run_id=stale.id, source_id=sid, chunk_index=0,
                content="partial", content_hash="h", token_estimate=1, metadata_={}))
    s.commit()
    stale_id = stale.id
    s.close()

    r = _client(session_factory, 1).post("/sources/index-unindexed")

    assert r.status_code == 200 and r.json()["indexed_count"] == 1
    s = session_factory()
    try:
        reaped = s.get(IndexRun, stale_id)
        assert reaped.status == "failed" and reaped.error == INTERRUPTED_RUN_ERROR
        assert s.query(Chunk).filter(Chunk.index_run_id == stale_id).count() == 0
        assert s.query(IndexRun).filter(IndexRun.status == "completed").count() == 1
    finally:
        s.close()


def test_recent_running_run_is_not_reaped(session_factory):
    """A run that may still be in progress in another request is left alone."""
    sid = _seed(session_factory, 1, "one.txt")
    s = session_factory()
    live = IndexRun(tenant_id=1, source_id=sid, source_version=1, embed_model="m", embed_dim=384,
                    chunk_size=800, chunk_overlap=120, chunk_count=0, status="running")
    s.add(live)
    s.commit()
    live_id = live.id
    s.close()

    _client(session_factory, 1).post("/sources/index-unindexed")

    s = session_factory()
    try:
        assert s.get(IndexRun, live_id).status == "running"
    finally:
        s.close()
