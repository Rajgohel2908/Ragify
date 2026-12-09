"""
Phase C — raw SQL, retrieval and structured-query tenant isolation
(PostgreSQL, local ragstudio_test only).

The test connection is the `postgres` superuser, which bypasses RLS exactly like
production (ALLOW_SUPERUSER_DB=1). Every isolation assertion below therefore proves the
APPLICATION layer on its own, through the real execution paths:

  retrieval/dense.py        retrieve_dense            (pgvector raw SQL on chunks)
  retrieval/filters.py      resolve_allowed_chunk_ids (metadata filter raw SQL)
  routing/context.py        build_schema_context / resolve_identifiers (raw SQL on records)
  structured/executor.py    execute_aggregation       (CTE / subquery raw SQL on records)

Defence in depth is checked separately: the ownership pre-checks
(owned_index_run_ids, assert_source_owned) are disabled with monkeypatch and the
tenant predicate inside the SQL must still keep tenant A's rows out.

Tenant A's rows carry a unique SECRET marker; tenant B must never receive it.
The RLS-only check under the NOBYPASSRLS role `locus_app` FAILS (never skips) when
the role or policies are missing.
"""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from db import (
    Assistant, Chunk, Connector, ConnectorAudit, Document, IndexRun, QueryFeedback,
    QueryRecord, Record, Source, SourceVersion, SyncRun, TenantIsolationError,
    set_tenant_context,
)

pytestmark = pytest.mark.pg


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def tenants(db):
    tag = uuid.uuid4().hex[:8]
    ids = []
    for label in ("a", "b"):
        ids.append(db.execute(text(
            "INSERT INTO tenants (name, slug, plan, status, limits, created_at) "
            "VALUES (:n, :s, 'free', 'active', '{}'::jsonb, NOW()) RETURNING id"
        ), {"n": f"RawSQL {label} {tag}", "s": f"rawsql-{label}-{tag}"}).scalar())
    db.commit()
    yield SimpleNamespace(a=ids[0], b=ids[1], tag=tag)
    db.rollback()
    db.info.pop("tenant_id", None)
    db.execute(text("RESET ROLE"))
    db.execute(text("DELETE FROM quality_reports WHERE tenant_id = ANY(:t)"), {"t": ids})
    db.execute(text("DELETE FROM tenants WHERE id = ANY(:t)"), {"t": ids})
    db.commit()


@pytest.fixture
def fake_embedder():
    from indexing import embedder as emb
    previous = emb._embedder_instance
    emb.set_embedder(emb.FakeEmbedder(dim=384))
    yield emb.get_embedder()
    emb._embedder_instance = previous


def _seed(db, tid, label, embedder):
    """One structured + indexed source for a tenant. Returns ids and its secret marker."""
    secret = f"SECRET-{label}-{uuid.uuid4().hex[:10]}"
    set_tenant_context(db, tid)
    src = Source(source_type="file", name=f"{label}_people.csv")
    db.add(src)
    db.flush()
    db.add(SourceVersion(source_id=src.id, version_no=1))
    for i, (emp, city, salary) in enumerate([
        (f"{label}-E001", f"{label}City", "100"),
        (f"{label}-E002", f"{label}City", "300"),
        (f"{label}-E003", f"{label}Town", "500"),
    ], start=1):
        db.add(Record(source_id=src.id, row_index=i, version_no=1, status="active",
                      data={"EmpID": emp, "City": city, "Salary": salary, "Note": secret}))
    doc = Document(source_id=src.id, modality="text", title=f"{label} doc",
                   content=f"Leave policy {secret}", content_hash=f"h-{secret}",
                   word_count=3, version_no=1, status="active")
    db.add(doc)
    db.flush()
    run = IndexRun(source_id=src.id, source_version=1, embed_model="fake", embed_dim=384,
                   chunk_size=800, chunk_overlap=120, status="completed")
    db.add(run)
    db.flush()
    content = f"Leave policy annual leave days {secret}"
    db.add(Chunk(index_run_id=run.id, source_id=src.id, document_id=doc.id, chunk_index=0,
                 content=content, content_hash=f"c-{secret}", token_estimate=8,
                 embedding=embedder.embed_query(content),
                 metadata_={"modality": "text", "source_type": "file", "title": f"{label} doc"}))
    db.commit()
    return SimpleNamespace(tid=tid, src=src.id, run=run.id, doc=doc.id, secret=secret)


@pytest.fixture
def seeded(db, tenants, fake_embedder):
    a = _seed(db, tenants.a, "A", fake_embedder)
    b = _seed(db, tenants.b, "B", fake_embedder)
    db.expunge_all()
    return SimpleNamespace(a=a, b=b, emb=fake_embedder)


def _as(db, tid):
    """Fresh request-like state bound to a tenant."""
    db.rollback()
    db.expunge_all()
    set_tenant_context(db, tid)
    return db


def _unbound(db):
    db.rollback()
    db.expunge_all()
    db.info.pop("tenant_id", None)
    return db


def _no_secret(obj, secret):
    assert secret not in repr(obj), "tenant A content leaked to tenant B"


# ─────────────────────────────────────────────────────────────────────────────
# 1. Dense retrieval
# ─────────────────────────────────────────────────────────────────────────────

def test_dense_retrieval_isolation(db, seeded):
    from retrieval.dense import retrieve_dense
    db = _as(db, seeded.b.tid)

    own, runs, _ = retrieve_dense(db, "annual leave", source_ids=[seeded.b.src],
                                  top_k=10, embedder=seeded.emb)
    assert own and {c["source_id"] for c in own} == {seeded.b.src}
    assert runs == [seeded.b.run]

    # tenant B naming tenant A's source id gets nothing
    stolen, runs, _ = retrieve_dense(db, "annual leave", source_ids=[seeded.a.src],
                                     top_k=10, embedder=seeded.emb)
    assert stolen == [] and runs == []

    # mixed list: only B's own chunks come back
    mixed, _, _ = retrieve_dense(db, "annual leave", source_ids=[seeded.a.src, seeded.b.src],
                                 top_k=10, embedder=seeded.emb)
    assert {c["source_id"] for c in mixed} == {seeded.b.src}
    _no_secret(mixed, seeded.a.secret)


def test_index_run_id_injection(db, seeded):
    from retrieval.dense import retrieve_dense
    db = _as(db, seeded.b.tid)

    for kwargs in (
        {"index_run_id": seeded.a.run},
        {"index_run_ids": [seeded.a.run]},
        {"index_run_ids": [seeded.a.run, seeded.b.run]},
    ):
        res, runs, _ = retrieve_dense(db, "annual leave", source_ids=[], top_k=10,
                                      embedder=seeded.emb, **kwargs)
        assert seeded.a.run not in runs
        assert all(c["index_run_id"] != seeded.a.run for c in res)
        _no_secret(res, seeded.a.secret)


def test_cross_tenant_chunk_id_injection(db, seeded):
    """allowed_chunk_ids naming tenant A's chunk cannot widen B's search."""
    from retrieval.dense import retrieve_dense
    a_chunk = _unbound(db).execute(text("SELECT id FROM chunks WHERE index_run_id = :r"),
                                   {"r": seeded.a.run}).scalar()
    db = _as(db, seeded.b.tid)
    res, _, _ = retrieve_dense(db, "annual leave", source_ids=[seeded.b.src], top_k=10,
                               embedder=seeded.emb, allowed_chunk_ids={a_chunk})
    assert res == []


def test_dense_sql_predicate_holds_without_ownership_precheck(db, seeded, monkeypatch):
    """Defence in depth: even if run ownership filtering were bypassed, the SQL keeps A out."""
    import retrieval.dense as dense
    monkeypatch.setattr(dense, "owned_index_run_ids", lambda _db, ids: list(ids))
    db = _as(db, seeded.b.tid)
    res, runs, _ = dense.retrieve_dense(db, "annual leave", source_ids=[], top_k=10,
                                        embedder=seeded.emb, index_run_ids=[seeded.a.run])
    assert runs == [seeded.a.run]          # pre-check disabled: forged id reaches SQL ...
    assert res == []                       # ... and the tenant predicate returns nothing
    _no_secret(res, seeded.a.secret)


def test_metadata_filter_sql_is_tenant_scoped(db, seeded):
    from retrieval.filters import RetrievalFilters, resolve_allowed_chunk_ids
    filt = RetrievalFilters(modality=["text"])
    db = _as(db, seeded.b.tid)
    assert resolve_allowed_chunk_ids(db, [seeded.a.run], filt) == set()
    assert len(resolve_allowed_chunk_ids(db, [seeded.a.run, seeded.b.run], filt)) == 1
    db = _as(db, seeded.a.tid)
    assert len(resolve_allowed_chunk_ids(db, [seeded.a.run], filt)) == 1   # owner still works


@pytest.mark.parametrize("strategy", ["dense", "lexical", "hybrid"])
def test_retrieval_pipeline_end_to_end(db, seeded, strategy):
    """Pipeline entry point (dense, BM25 lexical, hybrid) with B forging A's ids."""
    from retrieval.pipeline import execute_pipeline
    db = _as(db, seeded.b.tid)
    chunks, _info, _lat, run_ids = execute_pipeline(
        db, "annual leave policy", source_ids=[seeded.a.src, seeded.b.src],
        strategy=strategy, top_k=10, embedder=seeded.emb,
        index_run_ids=[seeded.a.run, seeded.b.run],
    )
    assert seeded.a.run not in run_ids
    assert all(c.get("source_id") != seeded.a.src for c in chunks)
    _no_secret(chunks, seeded.a.secret)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Routing context
# ─────────────────────────────────────────────────────────────────────────────

def test_context_retrieval_isolation(db, seeded):
    from routing.context import build_schema_context
    db = _as(db, seeded.b.tid)
    ctx = build_schema_context(db, [seeded.a.src, seeded.b.src])
    assert set(ctx.tables) == {seeded.b.src}
    assert ctx.all_source_ids == [seeded.b.src]
    _no_secret(ctx.tables, seeded.a.secret)
    assert "ACity" not in repr(ctx.tables[seeded.b.src].category_values)

    only_a = build_schema_context(db, [seeded.a.src])
    assert only_a.tables == {} and only_a.all_source_ids == []

    # identifier lookup cannot confirm A's identifiers
    assert ctx.resolve_identifiers(["a-e001", "b-e001"]) == {"b-e001"}


def test_context_forged_schema_identifier_probe(db, seeded):
    """A schema built for A, replayed in a B session, resolves nothing (SQL predicate)."""
    from routing.context import build_schema_context
    a_ctx = build_schema_context(_as(db, seeded.a.tid), [seeded.a.src])
    assert a_ctx.resolve_identifiers(["a-e001"]) == {"a-e001"}       # owner works
    _as(db, seeded.b.tid)
    a_ctx._db = db
    assert a_ctx.resolve_identifiers(["a-e001", "a-e002"]) == set()


# ─────────────────────────────────────────────────────────────────────────────
# 3. Structured executor (CTE, subqueries, top-n)
# ─────────────────────────────────────────────────────────────────────────────

def _schema(db, tid, src):
    from routing.context import build_schema_context
    return build_schema_context(_as(db, tid), [src]).tables[src]


def test_structured_query_isolation(db, seeded):
    from structured.executor import execute_aggregation
    a_schema = _schema(db, seeded.a.tid, seeded.a.src)
    b_schema = _schema(db, seeded.b.tid, seeded.b.src)

    db = _as(db, seeded.b.tid)
    own = execute_aggregation(db, b_schema, "sum", column="Salary")
    assert own["result_value"] == 900 and own["rows_considered"] == 3

    with pytest.raises(TenantIsolationError):
        execute_aggregation(db, a_schema, "sum", column="Salary")
    with pytest.raises(TenantIsolationError):
        execute_aggregation(db, a_schema, "max", column="Salary", template="top_n", top_n=3)


def test_structured_sql_predicate_holds_without_ownership_precheck(db, seeded, monkeypatch):
    """Cross-tenant source id injection with the pre-check disabled: every raw query
    (canonical-spelling lookup, CTE, top-n, outlier EXISTS subquery) still returns nothing."""
    import structured.executor as ex
    a_schema = _schema(db, seeded.a.tid, seeded.a.src)
    monkeypatch.setattr(ex, "assert_source_owned", lambda *_a, **_k: None)
    db = _as(db, seeded.b.tid)

    agg = ex.execute_aggregation(db, a_schema, "sum", column="Salary", group_by="City",
                                 filters=[("City", "acity")])
    assert agg["rows_considered"] == 0 and agg["result_value"] in (None, 0)
    assert not agg.get("groups")
    _no_secret(agg, seeded.a.secret)

    top = ex.execute_aggregation(db, a_schema, "max", column="Salary", template="top_n", top_n=3)
    assert top["rows_considered"] == 0
    _no_secret(top, seeded.a.secret)
    assert "a-E00" not in repr(top)

    cnt = ex.execute_aggregation(db, a_schema, "count")
    assert cnt["rows_considered"] == 0


def test_answer_path_cross_tenant_question(db, seeded):
    """Full query execution (router -> structured / RAG -> LLM) for B naming A's source."""
    from generation.answer import execute_query
    from generation.llm import FakeLLMClient
    db = _as(db, seeded.b.tid)
    llm = FakeLLMClient()
    out = execute_query(db, "What is the total Salary?", source_ids=[seeded.a.src],
                        llm_client=llm, embedder=seeded.emb)
    _no_secret(out, seeded.a.secret)
    assert "a-E00" not in repr(out)
    db.commit()
    q_tenants = {r[0] for r in _unbound(db).execute(text(
        "SELECT DISTINCT tenant_id FROM queries WHERE source_ids && ARRAY[:s]::int[]"),
        {"s": seeded.a.src})}
    assert seeded.a.tid not in q_tenants         # nothing recorded under A by B's request


# ─────────────────────────────────────────────────────────────────────────────
# 4. Missing tenant context fails closed
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("tenant_state", ["unbound", "sentinel"])
def test_missing_tenant_context_fails_closed(db, seeded, tenant_state):
    from retrieval.dense import retrieve_dense
    from retrieval.filters import RetrievalFilters, resolve_allowed_chunk_ids
    from routing.context import build_schema_context
    from structured.executor import execute_aggregation

    a_schema = _schema(db, seeded.a.tid, seeded.a.src)
    db = _unbound(db)
    if tenant_state == "sentinel":
        set_tenant_context(db, None)          # what get_db binds before auth: -1

    with pytest.raises(TenantIsolationError):
        retrieve_dense(db, "annual leave", source_ids=[seeded.a.src], embedder=seeded.emb)
    with pytest.raises(TenantIsolationError):
        retrieve_dense(db, "annual leave", source_ids=[], index_run_ids=[seeded.a.run],
                       embedder=seeded.emb)
    with pytest.raises(TenantIsolationError):
        resolve_allowed_chunk_ids(db, [seeded.a.run], RetrievalFilters(modality=["text"]))
    with pytest.raises(TenantIsolationError):
        build_schema_context(db, [seeded.a.src])
    with pytest.raises(TenantIsolationError):
        execute_aggregation(db, a_schema, "count")


def test_eval_background_requires_tenant(db, seeded):
    from routers.eval import run_evaluation_background
    for bad in (None, 0, -1):
        with pytest.raises(ValueError):
            run_evaluation_background(123456789, bad)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Pooled connections never carry a tenant into the next checkout
# ─────────────────────────────────────────────────────────────────────────────

def test_tenant_guc_does_not_survive_on_pooled_connection(db, tenants):
    url = db.get_bind().url
    engine = create_engine(url, pool_size=1, max_overflow=0)
    Session = sessionmaker(bind=engine)
    try:
        s1 = Session()
        set_tenant_context(s1, tenants.a)
        pid1 = s1.execute(text("SELECT pg_backend_pid()")).scalar()
        assert s1.execute(text("SELECT current_setting('locus.tenant_id', true)")).scalar() == str(tenants.a)
        s1.commit()
        s1.close()

        s2 = Session()                      # no tenant bound (startup task / script)
        pid2 = s2.execute(text("SELECT pg_backend_pid()")).scalar()
        assert pid1 == pid2, "pool_size=1 must reuse the same backend connection"
        leaked = s2.execute(text("SELECT current_setting('locus.tenant_id', true)")).scalar()
        assert leaked in (None, ""), f"tenant context leaked across pooled checkout: {leaked!r}"
        s2.close()

        s3 = Session()                      # bound session: re-applied after every commit
        set_tenant_context(s3, tenants.b)
        s3.commit()
        assert s3.execute(text("SELECT current_setting('locus.tenant_id', true)")).scalar() == str(tenants.b)
        s3.close()
    finally:
        engine.dispose()


# ─────────────────────────────────────────────────────────────────────────────
# 6. Background indexing
# ─────────────────────────────────────────────────────────────────────────────

def test_background_indexing_is_tenant_bound(db, seeded):
    from fastapi import HTTPException
    from retrieval.dense import retrieve_dense
    from routers.indexing import perform_indexing

    db = _as(db, seeded.b.tid)
    with pytest.raises(HTTPException) as exc:
        perform_indexing(db, seeded.a.src, version=1)       # B cannot index A's source
    assert exc.value.status_code == 404

    db = _as(db, seeded.a.tid)
    run = perform_indexing(db, seeded.a.src, version=1)
    db.commit()
    run_id, run_tenant = run.id, run.tenant_id
    assert run_tenant == seeded.a.tid
    chunk_tenants = {r[0] for r in _unbound(db).execute(
        text("SELECT DISTINCT tenant_id FROM chunks WHERE index_run_id = :r"), {"r": run_id})}
    assert chunk_tenants == {seeded.a.tid}

    db = _as(db, seeded.b.tid)
    res, runs, _ = retrieve_dense(db, "annual leave", source_ids=[], index_run_ids=[run_id],
                                  embedder=seeded.emb)
    assert res == [] and runs == []


# ─────────────────────────────────────────────────────────────────────────────
# 7. Connector sync / webhook error sanitization
# ─────────────────────────────────────────────────────────────────────────────

LEAKY = "row value 123-45-6789 password=hunter2 postgres://u:hunter2@db/x"


class _ExplodingImpl:
    def __getattr__(self, name):
        def boom(*_a, **_k):
            raise RuntimeError(LEAKY)
        return boom


def test_connector_sync_and_webhook_errors_are_sanitized(db, tenants, monkeypatch):
    import connectors.pipeline as pipeline
    import connectors.registry as registry
    import routers.tenants as tenants_router

    sent = []
    monkeypatch.setattr(pipeline, "decrypt_secret", lambda *a, **k: "pw")
    monkeypatch.setattr(registry, "get_connector_impl", lambda _t: _ExplodingImpl())
    monkeypatch.setattr(tenants_router, "dispatch_tenant_webhooks",
                        lambda _db, tid, event, payload: sent.append((tid, event, payload)) or 1)

    db = _as(db, tenants.a)
    conn = Connector(tenant_id=tenants.a, type="postgres", name="leaky",
                     config={"selected_tables": ["public.t1", "public.t2"], "host": "h"},
                     secret_ciphertext=b"x", secret_nonce=b"y", key_id="k", secret_fingerprint="f")
    db.add(conn)
    db.commit()
    conn_id = conn.id

    with pytest.raises(Exception):
        pipeline.run_connector_sync(db, tenant_id=tenants.a, connector_id=conn_id)

    db = _as(db, tenants.a)
    run = db.query(SyncRun).filter(SyncRun.connector_id == conn_id).one()
    audits = db.query(ConnectorAudit).filter(ConnectorAudit.connector_id == conn_id).all()
    assert run.status == "failed"
    for blob in [run.error, [a.details for a in audits], sent]:
        assert "hunter2" not in repr(blob) and "123-45-6789" not in repr(blob), blob
    assert "reference" in run.error.lower()
    assert sent and sent[0][0] == tenants.a and sent[0][1] == "sync_failed"
    assert sent[0][2]["error_ref"]


def test_webhook_dispatch_only_reaches_own_tenant(db, tenants, monkeypatch):
    """Dispatch reads the tenant's own hooks; a B session cannot trigger A's hooks."""
    import routers.tenants as tr
    posted = []

    class _Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, json=None): posted.append((url, json))

    import httpx
    monkeypatch.setattr(httpx, "Client", _Client)
    monkeypatch.setattr("crawler.ssrf_guard.validate_url", lambda u: u)

    db = _as(db, tenants.a)
    db.execute(text(
        "INSERT INTO tenant_webhooks (tenant_id, url, events, enabled, created_at) "
        "VALUES (:t, 'https://a.example/hook', CAST(:ev AS jsonb), true, NOW())"),
        {"t": tenants.a, "ev": '["*"]'})
    db.commit()

    db = _as(db, tenants.b)
    assert tr.dispatch_tenant_webhooks(db, tenants.a, "sync_failed", {"error": "x"}) == 0
    assert posted == []
    db = _as(db, tenants.a)
    assert tr.dispatch_tenant_webhooks(db, tenants.a, "sync_failed", {"error": "x"}) == 1


def test_connector_config_errors_do_not_echo_secrets():
    from pydantic import BaseModel, ValidationError
    from routers.connectors import _safe_config_error

    class M(BaseModel):
        port: int

    try:
        M(port="hunter2-not-a-port")
    except ValidationError as e:
        msg = _safe_config_error(e)
    assert "hunter2" not in msg and "port" in msg
    assert "hunter2" not in _safe_config_error(ValueError("bad postgres://u:hunter2@h/db"))
    assert _safe_config_error(RuntimeError(LEAKY)) == "invalid connection settings"
    assert _safe_config_error(ValueError("Connection string is missing a hostname.")) == \
        "Connection string is missing a hostname."


# ─────────────────────────────────────────────────────────────────────────────
# 8. Public feedback cannot attach to another tenant's query
# ─────────────────────────────────────────────────────────────────────────────

def test_public_feedback_tenant_resolution(db, seeded):
    import main as main_mod
    db = _as(db, seeded.a.tid)
    q = QueryRecord(question="q", source_ids=[seeded.a.src], index_run_ids=[], top_k=5,
                    min_score=0.1, status="answered")
    db.add(q)
    db.commit()
    a_query = q.id
    db = _as(db, seeded.b.tid)
    asst = Assistant(name="B public", slug=f"b-pub-{uuid.uuid4().hex[:8]}", is_public=True)
    db.add(asst)
    db.commit()
    b_slug = asst.slug

    client = TestClient(main_mod.app)
    r = client.post("/v1/feedback", json={"query_id": a_query, "rating": "down"})
    assert r.status_code == 404                                    # no default tenant
    r = client.post("/v1/feedback", json={"query_id": a_query, "assistant_slug": b_slug,
                                          "rating": "down"})
    assert r.status_code == 404                                    # A's query via B's assistant
    r = client.post("/v1/feedback", json={"assistant_slug": b_slug, "rating": "up"})
    assert r.status_code == 200, r.text

    rows = _unbound(db).execute(text(
        "SELECT tenant_id, query_id FROM query_feedback WHERE tenant_id = ANY(:t)"),
        {"t": [seeded.a.tid, seeded.b.tid]}).fetchall()
    assert [(t, qid) for t, qid in rows] == [(seeded.b.tid, None)]


# ─────────────────────────────────────────────────────────────────────────────
# 9. Database layer alone: RLS under locus_app on the raw-SQL tables
# ─────────────────────────────────────────────────────────────────────────────

RAW_SQL_TABLES = ("chunks", "records", "index_runs", "sources")


def test_rls_locus_app_on_raw_sql_tables(db, seeded):
    role = db.execute(text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")).fetchone()
    if role is None:
        pytest.fail("ENVIRONMENT PREREQUISITE MISSING: role 'locus_app' does not exist. "
                    "Run scripts/setup_test_db.py.")
    if role[0]:
        pytest.fail("ENVIRONMENT PREREQUISITE INVALID: role 'locus_app' has BYPASSRLS.")
    missing = [t for t in RAW_SQL_TABLES if not db.execute(text(
        "SELECT relrowsecurity FROM pg_class WHERE relname = :t"), {"t": t}).scalar()]
    if missing:
        pytest.fail(f"ENVIRONMENT PREREQUISITE MISSING: RLS not enabled on {missing}.")

    db = _unbound(db)

    def visible(guc):
        db.execute(text("SET ROLE locus_app"))
        db.execute(text("SELECT set_config('locus.tenant_id', :t, true)"), {"t": str(guc)})
        try:
            return {
                "chunks": db.execute(text("SELECT count(*) FROM chunks WHERE index_run_id = ANY(:r)"),
                                     {"r": [seeded.a.run]}).scalar(),
                "records": db.execute(text("SELECT count(*) FROM records WHERE source_id = :s"),
                                      {"s": seeded.a.src}).scalar(),
                "index_runs": db.execute(text("SELECT count(*) FROM index_runs WHERE id = :r"),
                                         {"r": seeded.a.run}).scalar(),
                "sources": db.execute(text("SELECT count(*) FROM sources WHERE id = :s"),
                                      {"s": seeded.a.src}).scalar(),
                "join": db.execute(text(
                    "SELECT count(*) FROM chunks c JOIN records r ON r.source_id = c.source_id "
                    "WHERE c.index_run_id = :r"), {"r": seeded.a.run}).scalar(),
            }
        finally:
            db.rollback()
            db.execute(text("RESET ROLE"))

    as_a, as_b, as_none = visible(seeded.a.tid), visible(seeded.b.tid), visible("")
    assert all(n > 0 for n in as_a.values()), as_a
    assert all(n == 0 for n in as_b.values()), as_b
    assert all(n == 0 for n in as_none.values()), as_none
