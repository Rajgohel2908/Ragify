"""
Phase C release gate — transaction isolation and structured-query forgery
(PostgreSQL, local ragstudio_test only).

Transaction isolation: a dedicated engine with pool_size=1 forces every session onto the
SAME backend connection (asserted via pg_backend_pid), so any state that survives a
checkout, commit or rollback would be observed by the next session. Both layers are
checked on each step:
  * the application binding  (session.info["tenant_id"])  -> ORM guard + raw SQL predicate
  * the database binding     (current_setting('locus.tenant_id'))  -> RLS, verified by
    actually reading rows with SET LOCAL ROLE locus_app (NOBYPASSRLS).

Structured forgery: caller-built StructuredTableSchema objects (forged source ids,
injected column / group-by / filter text, swapped context table keys) must never widen
what tenant B can read.
"""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from db import (
    Chunk, IndexRun, Record, Source, SourceVersion, TenantIsolationError, set_tenant_context,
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
        ), {"n": f"TxIso {label} {tag}", "s": f"txiso-{label}-{tag}"}).scalar())
    db.commit()
    yield SimpleNamespace(a=ids[0], b=ids[1])
    db.rollback()
    db.info.pop("tenant_id", None)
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


@pytest.fixture
def one_conn(db):
    """Sessions that are guaranteed to share one backend connection."""
    role = db.execute(text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")).fetchone()
    if role is None or role[0]:
        pytest.fail("ENVIRONMENT PREREQUISITE: role 'locus_app' must exist without BYPASSRLS "
                    "(run scripts/setup_test_db.py).")
    engine = create_engine(db.get_bind().url, pool_size=1, max_overflow=0)
    yield sessionmaker(bind=engine)
    engine.dispose()


def _seed_records(db, tid, label):
    set_tenant_context(db, tid)
    src = Source(source_type="file", name=f"{label}.csv")
    db.add(src)
    db.flush()
    db.add(SourceVersion(source_id=src.id, version_no=1))
    for i, (emp, city, sal) in enumerate([(f"{label}-E1", f"{label}City", "10"),
                                          (f"{label}-E2", f"{label}City", "20"),
                                          (f"{label}-E3", f"{label}Town", "30")], start=1):
        db.add(Record(source_id=src.id, row_index=i, version_no=1, status="active",
                      data={"EmpID": emp, "City": city, "Salary": sal}))
    db.commit()
    sid = src.id
    db.expunge_all()
    return sid


@pytest.fixture
def seeded(db, tenants):
    a = _seed_records(db, tenants.a, "A")
    b = _seed_records(db, tenants.b, "B")
    db.info.pop("tenant_id", None)
    return SimpleNamespace(a_src=a, b_src=b, a=tenants.a, b=tenants.b)


def _pid(s):
    return s.execute(text("SELECT pg_backend_pid()")).scalar()


def _guc(s):
    return s.execute(text("SELECT current_setting('locus.tenant_id', true)")).scalar()


def _rls_visible(s, source_id):
    """Rows of `source_id` readable by the NOBYPASSRLS role inside the current transaction."""
    s.execute(text("SET LOCAL ROLE locus_app"))
    n = s.execute(text("SELECT count(*) FROM records WHERE source_id = :s"), {"s": source_id}).scalar()
    return n


def _orm_visible(s, source_id):
    return s.query(Record).filter(Record.source_id == source_id).count()


# ─────────────────────────────────────────────────────────────────────────────
# Task 3 — transaction isolation on a pooled connection
# ─────────────────────────────────────────────────────────────────────────────

def test_tenant_a_then_tenant_b_same_connection(one_conn, seeded):
    s1 = one_conn()
    set_tenant_context(s1, seeded.a)
    pid = _pid(s1)
    assert _guc(s1) == str(seeded.a)
    assert _orm_visible(s1, seeded.a_src) == 3
    assert _rls_visible(s1, seeded.a_src) == 3
    s1.commit()
    s1.close()

    s2 = one_conn()
    assert "tenant_id" not in s2.info                       # nothing inherited app-side
    set_tenant_context(s2, seeded.b)
    assert _pid(s2) == pid
    assert _guc(s2) == str(seeded.b)
    assert _orm_visible(s2, seeded.a_src) == 0
    assert _rls_visible(s2, seeded.a_src) == 0
    assert _rls_visible(s2, seeded.b_src) == 3
    s2.rollback()
    s2.close()


def test_tenant_a_then_unbound_session_same_connection(one_conn, seeded):
    s1 = one_conn()
    set_tenant_context(s1, seeded.a)
    pid = _pid(s1)
    s1.commit()
    s1.close()

    s2 = one_conn()
    assert _pid(s2) == pid
    assert "tenant_id" not in s2.info
    assert _guc(s2) in (None, "")
    assert _rls_visible(s2, seeded.a_src) == 0               # unset tenant -> no rows
    s2.rollback()
    s2.close()


def test_tenant_a_then_unbound_after_rollback_and_close_without_commit(one_conn, seeded):
    """Session closed mid-transaction (request aborted) must not leak either."""
    s1 = one_conn()
    set_tenant_context(s1, seeded.a)
    _orm_visible(s1, seeded.a_src)
    s1.close()                                               # implicit rollback on checkin

    s2 = one_conn()
    assert _guc(s2) in (None, "")
    assert _rls_visible(s2, seeded.a_src) == 0
    s2.rollback()
    s2.close()


def test_commit_then_next_transaction_keeps_own_tenant(one_conn, seeded):
    s = one_conn()
    set_tenant_context(s, seeded.a)
    s.commit()                                               # transaction 1 ends
    assert _guc(s) == str(seeded.a)                          # transaction 2: re-applied
    assert _rls_visible(s, seeded.a_src) == 3
    s.commit()
    set_tenant_context(s, seeded.b)                          # switch, then new transaction
    s.commit()
    assert _guc(s) == str(seeded.b)
    assert _orm_visible(s, seeded.a_src) == 0
    assert _rls_visible(s, seeded.a_src) == 0
    s.rollback()
    s.close()


def test_rollback_then_next_transaction(one_conn, seeded):
    s = one_conn()
    set_tenant_context(s, seeded.a)
    with pytest.raises(Exception):
        s.execute(text("SELECT 1/0"))
    s.rollback()
    assert _guc(s) == str(seeded.a)
    assert _rls_visible(s, seeded.a_src) == 3
    s.rollback()

    # tenant switched inside a transaction that is then rolled back
    set_tenant_context(s, seeded.b)
    s.rollback()
    assert _guc(s) == str(seeded.b)                          # binding follows the session
    assert _rls_visible(s, seeded.a_src) == 0
    s.rollback()
    s.close()

    s2 = one_conn()
    assert _guc(s2) in (None, "")
    s2.rollback()
    s2.close()


def test_background_indexing_after_transaction_boundaries(one_conn, seeded, fake_embedder):
    """B request -> A background indexing -> unbound job, all on one backend connection."""
    from retrieval.dense import retrieve_dense
    from routers.indexing import perform_indexing

    s_b = one_conn()
    set_tenant_context(s_b, seeded.b)
    pid = _pid(s_b)
    s_b.commit()
    s_b.close()

    s_a = one_conn()                                         # background job for tenant A
    set_tenant_context(s_a, seeded.a)
    assert _pid(s_a) == pid
    run = perform_indexing(s_a, seeded.a_src, version=1)
    s_a.commit()
    run_id = run.id
    assert run.tenant_id == seeded.a
    tenants_in_chunks = {r[0] for r in s_a.execute(
        text("SELECT DISTINCT tenant_id FROM chunks WHERE index_run_id = :r"), {"r": run_id})}
    assert tenants_in_chunks == {seeded.a}
    s_a.commit()
    s_a.close()

    s_b2 = one_conn()                                        # next request: tenant B
    set_tenant_context(s_b2, seeded.b)
    res, runs, _ = retrieve_dense(s_b2, "EmpID", source_ids=[], index_run_ids=[run_id],
                                  embedder=fake_embedder)
    assert res == [] and runs == []
    s_b2.execute(text("SET LOCAL ROLE locus_app"))
    assert s_b2.execute(text("SELECT count(*) FROM chunks WHERE index_run_id = :r"),
                        {"r": run_id}).scalar() == 0
    s_b2.rollback()
    s_b2.close()

    s_none = one_conn()                                      # unbound job afterwards
    with pytest.raises(TenantIsolationError):
        retrieve_dense(s_none, "EmpID", source_ids=[], index_run_ids=[run_id],
                       embedder=fake_embedder)
    s_none.rollback()
    s_none.close()


def test_sequential_http_requests_do_not_inherit_tenant(seeded, monkeypatch):
    """Real get_db (no override) through the app: A request, then B request."""
    from fastapi.testclient import TestClient
    from auth.dependencies import AuthContext, get_current_auth, require_tenant  # noqa: F401
    import db as db_mod
    import main as main_mod

    seen = []
    real_set = db_mod.set_tenant_context

    def make_auth(tid):
        return AuthContext(
            user=SimpleNamespace(id=tid, email=f"u{tid}@t.local", is_platform_admin=False, status="active"),
            tenant=SimpleNamespace(id=tid, name="t", slug="t"),
            membership=SimpleNamespace(role="owner"), role="owner",
            session=SimpleNamespace(id=tid, tenant_id=tid),
        )

    app = main_mod.app
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.pop(db_mod.get_db, None)       # use the real request session
    try:
        client = TestClient(app)
        for tid, own, other in ((seeded.a, seeded.a_src, seeded.b_src),
                                (seeded.b, seeded.b_src, seeded.a_src),
                                (seeded.a, seeded.a_src, seeded.b_src)):
            app.dependency_overrides[get_current_auth] = (lambda t=tid: make_auth(t))
            ok = client.get(f"/sources/{own}")
            assert ok.status_code == 200, ok.text
            denied = client.get(f"/sources/{other}")
            assert denied.status_code == 404, denied.text
            seen.append(tid)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
    assert seen == [seeded.a, seeded.b, seeded.a]


# ─────────────────────────────────────────────────────────────────────────────
# Task 4 — structured query security with caller-controlled schema
# ─────────────────────────────────────────────────────────────────────────────

def _forged(source_id, **over):
    from routing.context import StructuredTableSchema
    base = dict(source_id=source_id, source_name="forged", version=1,
                columns=["EmpID", "City", "Salary"],
                column_roles={"EmpID": "identifier", "City": "category", "Salary": "numeric"},
                dtypes={}, category_values={}, identifier_columns=["EmpID"],
                numeric_columns=["Salary"])
    base.update(over)
    return StructuredTableSchema(**base)


def test_forged_schema_cross_tenant_source_is_refused(db, seeded):
    from structured.executor import execute_aggregation
    set_tenant_context(db, seeded.b)
    forged = _forged(seeded.a_src)
    for kwargs in (
        dict(op="count"),
        dict(op="sum", column="Salary"),
        dict(op="avg", column="Salary", group_by="City"),
        dict(op="sum", column="Salary", filters=[("City", "ACity")]),
        dict(op="max", column="Salary", template="top_n", top_n=10),
        dict(op="count", version=999),
    ):
        with pytest.raises(TenantIsolationError):
            execute_aggregation(db, forged, **kwargs)
    db.rollback()


def test_forged_schema_injection_text_is_bound_not_executed(db, seeded, monkeypatch):
    """Injection payloads in column / group-by / filter names and values, against B's own
    source and against A's source with the ownership pre-check disabled."""
    import structured.executor as ex
    payloads = [
        "Salary') OR 1=1 --",
        "x' OR tenant_id <> tenant_id --",
        "City\"; SELECT * FROM records; --",
    ]
    cols = ["EmpID", "City", "Salary"] + payloads
    set_tenant_context(db, seeded.b)

    # B's own source: payloads are whitelisted column NAMES but only ever bound as params
    own = _forged(seeded.b_src, columns=cols)
    for p in payloads:
        r = ex.execute_aggregation(db, own, "sum", column=p)
        assert r["rows_considered"] == 3 and r["rows_used"] == 0     # no such key in data
        r = ex.execute_aggregation(db, own, "count", group_by=p)
        assert r["rows_considered"] == 3
        r = ex.execute_aggregation(db, own, "count", filters=[("City", p)])
        assert r["rows_considered"] == 0
    # columns not in the schema are rejected before any SQL
    with pytest.raises(ValueError):
        ex.execute_aggregation(db, _forged(seeded.b_src), "sum", column="tenant_id")

    # A's source with the pre-check removed: the SQL predicate alone holds
    monkeypatch.setattr(ex, "assert_source_owned", lambda *_a, **_k: None)
    forged_a = _forged(seeded.a_src, columns=cols)
    for p in payloads:
        for kwargs in (dict(op="sum", column=p), dict(op="count", group_by=p),
                       dict(op="count", filters=[("City", p)]),
                       dict(op="max", column="Salary", template="top_n", top_n=10),
                       dict(op="avg", column="Salary", group_by="City",
                            filters=[("City", "ACity")])):
            r = ex.execute_aggregation(db, forged_a, **kwargs)
            assert r["rows_considered"] == 0, (kwargs, r)
            assert "A-E" not in repr(r) and "ACity" not in repr(r.get("groups"))
    db.rollback()


def test_forged_context_table_keys_and_identifiers(db, seeded):
    """A KBSchemaContext whose table dict is keyed / pointed at A's source, used by B."""
    from routing.context import KBSchemaContext
    set_tenant_context(db, seeded.b)
    ctx = KBSchemaContext(tables={seeded.a_src: _forged(seeded.a_src)},
                          all_source_ids=[seeded.a_src], _db=db)
    assert ctx.resolve_identifiers(["a-e1", "a-e2", "a-e3"]) == set()
    # mismatched: key says B, schema says A -> lookup runs on the KEY, still tenant-filtered
    ctx2 = KBSchemaContext(tables={seeded.b_src: _forged(seeded.a_src)}, _db=db)
    assert ctx2.resolve_identifiers(["a-e1", "b-e1"]) == {"b-e1"}
    db.rollback()


def test_forged_version_and_status_cannot_reach_other_tenant(db, seeded):
    from structured.executor import execute_aggregation
    set_tenant_context(db, seeded.b)
    own = _forged(seeded.b_src, version=1)
    assert execute_aggregation(db, own, "count")["rows_considered"] == 3
    assert execute_aggregation(db, _forged(seeded.b_src, version=42), "count")["rows_considered"] == 0
    db.rollback()
