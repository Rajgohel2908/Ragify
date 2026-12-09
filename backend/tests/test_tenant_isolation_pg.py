"""
Phase B — application-wide tenant isolation (PostgreSQL, local ragstudio_test only).

Two independent tenants are exercised across every module whose call sites previously
relied on an implicit tenant_id default of 1:
  evaluation (suites, items, runs, results), cleaning (column roles, proposals),
  document overrides, recommender (recommendations, pipeline configs) and the RAG
  doctor (reports, findings, pipeline configs, verification runs).

Two enforcement layers are verified independently:
  1. The application tenant guard (db.py). The test connection is the `postgres`
     superuser, which bypasses RLS exactly like production (ALLOW_SUPERUSER_DB=1),
     so anything isolated here is isolated by the application alone.
  2. PostgreSQL RLS under the NOBYPASSRLS role `locus_app`. A missing role / policy
     FAILS the test (environment prerequisite), it is never skipped.
"""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import config
from auth.dependencies import AuthContext, get_current_auth
from db import (
    CleaningProposal, ColumnRole, DoctorFinding, DoctorReport, Document, DocumentOverride,
    EvalItem, EvalResult, EvalRun, EvalSuite, PipelineConfig, QueryRecord, Recommendation,
    Source, TenantIsolationError, set_tenant_context,
)

pytestmark = pytest.mark.pg

AFFECTED_TABLES = (
    "eval_suites", "eval_items", "eval_runs", "eval_results", "cleaning_proposals",
    "column_roles", "document_overrides", "recommendations", "pipeline_configs",
    "doctor_reports", "doctor_findings",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def tenants(db):
    """Two fresh tenants; everything they own is removed via ON DELETE CASCADE."""
    tag = uuid.uuid4().hex[:8]
    ids = []
    for label in ("a", "b"):
        ids.append(db.execute(text(
            "INSERT INTO tenants (name, slug, plan, status, limits, created_at) "
            "VALUES (:n, :s, 'free', 'active', '{}'::jsonb, NOW()) RETURNING id"
        ), {"n": f"Isolation {label} {tag}", "s": f"iso-{label}-{tag}"}).scalar())
    db.commit()
    yield SimpleNamespace(a=ids[0], b=ids[1])
    db.rollback()
    db.info.pop("tenant_id", None)
    db.execute(text("RESET ROLE"))
    db.execute(text("SELECT set_config('locus.tenant_id', '', false)"))
    db.execute(text("DELETE FROM quality_reports WHERE tenant_id = ANY(:t)"), {"t": ids})
    db.execute(text("DELETE FROM tenants WHERE id = ANY(:t)"), {"t": ids})
    db.commit()


@pytest.fixture
def no_storage(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")


@pytest.fixture
def fake_embedder():
    from indexing import embedder as emb
    previous = emb._embedder_instance
    emb.set_embedder(emb.FakeEmbedder(dim=384))
    yield
    emb._embedder_instance = previous


class Actor:
    """Switches the authenticated tenant like a new request would (fresh identity map)."""

    def __init__(self, db):
        import main as main_mod
        self.db = db
        self.app = main_mod.app
        self.client = TestClient(self.app)

    def as_tenant(self, tid):
        auth = AuthContext(
            user=SimpleNamespace(id=tid, email=f"u{tid}@test.local", is_platform_admin=False, status="active"),
            tenant=SimpleNamespace(id=tid, name=f"T{tid}", slug=f"t{tid}"),
            membership=SimpleNamespace(role="owner"),
            role="owner",
            session=SimpleNamespace(id=tid, tenant_id=tid),
        )
        self.db.rollback()
        self.db.expunge_all()
        self.app.dependency_overrides[get_current_auth] = lambda: auth
        return self.client

    def observer(self):
        """Unscoped verification view (no tenant bound)."""
        self.db.rollback()
        self.db.expunge_all()
        self.db.info.pop("tenant_id", None)
        return self.db


def _upload(client, name, data, mime):
    r = client.post("/upload", files={"file": (name, data, mime)})
    assert r.status_code == 200, r.text
    return r.json()


# ─────────────────────────────────────────────────────────────────────────────
# 1. Application guard: SELECT / UPDATE / DELETE / INSERT on PostgreSQL superuser
# ─────────────────────────────────────────────────────────────────────────────

def _suite(db, tid, name):
    set_tenant_context(db, tid)
    s = EvalSuite(name=name, source_ids=[], suite_hash="")
    db.add(s)
    db.commit()
    return s.id


def test_guard_select_update_delete_isolation(db, tenants):
    a_id = _suite(db, tenants.a, "A suite")
    b_id = _suite(db, tenants.b, "B suite")
    db.expunge_all()

    set_tenant_context(db, tenants.a)
    visible = {s.id for s in db.query(EvalSuite).filter(EvalSuite.id.in_([a_id, b_id]))}
    assert visible == {a_id}                                         # SELECT
    assert db.get(EvalSuite, b_id) is None                           # PK lookup
    assert db.query(EvalSuite).filter(EvalSuite.id == b_id).update(
        {EvalSuite.name: "hijacked"}, synchronize_session=False) == 0   # UPDATE
    assert db.query(EvalSuite).filter(EvalSuite.id == b_id).delete(
        synchronize_session=False) == 0                              # DELETE
    db.commit()

    db.info.pop("tenant_id", None)
    db.expunge_all()
    b = db.get(EvalSuite, b_id)
    assert b is not None and b.name == "B suite" and b.tenant_id == tenants.b


def test_guard_insert_rules(db, tenants):
    set_tenant_context(db, tenants.a)
    filled = EvalSuite(name="implicit", source_ids=[], suite_hash="")
    db.add(filled)
    db.flush()
    assert filled.tenant_id == tenants.a                             # filled from the request tenant

    db.add(EvalSuite(tenant_id=tenants.b, name="cross", source_ids=[], suite_hash=""))
    with pytest.raises(TenantIsolationError):
        db.flush()                                                   # cross-tenant INSERT refused
    db.rollback()

    set_tenant_context(db, tenants.a)
    own = db.query(EvalSuite).filter(EvalSuite.name == "implicit").first()
    assert own is None                                               # rolled back above
    s = EvalSuite(name="mine", source_ids=[], suite_hash="")
    db.add(s)
    db.commit()
    s.tenant_id = tenants.b
    with pytest.raises(TenantIsolationError):
        db.flush()                                                   # re-parenting refused
    db.rollback()

    set_tenant_context(db, None)                                     # fail-closed sentinel (-1)
    db.add(EvalSuite(name="orphan", source_ids=[], suite_hash=""))
    with pytest.raises(TenantIsolationError):
        db.flush()                                                   # no implicit tenant 1
    db.rollback()


def test_request_without_workspace_is_refused(db, tenants):
    """A user with no tenant used to be bound to tenant 1 via `auth.tenant_id or 1`."""
    import main as main_mod
    auth = AuthContext(
        user=SimpleNamespace(id=1, email="nobody@test.local", is_platform_admin=False, status="active"),
        tenant=None, membership=None, role=None, session=SimpleNamespace(id=1, tenant_id=None),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: auth
    r = TestClient(main_mod.app).get("/eval/suites")
    assert r.status_code == 403
    assert "No workspace selected" in r.json()["detail"]


# ─────────────────────────────────────────────────────────────────────────────
# 2. Module-by-module two-tenant tests through the real endpoints
# ─────────────────────────────────────────────────────────────────────────────

def test_evaluation_module_two_tenants(db, tenants, no_storage):
    from evaluation.matrix import generate_matrix_runs
    actor = Actor(db)

    ca = actor.as_tenant(tenants.a)
    src = _upload(ca, "eval.txt", b"Alpha facts. Beta facts.", "text/plain")["source_id"]
    r = ca.post("/eval/suites", json={"name": "A eval", "source_ids": [src]})
    assert r.status_code == 201, r.text
    suite_a = r.json()["id"]
    r = ca.post(f"/eval/suites/{suite_a}/items/import",
                json=[{"question": "What is alpha?", "item_type": "unanswerable"}])
    assert r.status_code == 200, r.text
    r = ca.post(f"/eval/suites/{suite_a}/items",
                json={"question": "And beta?", "item_type": "unanswerable"})
    assert r.status_code == 201, r.text
    r = ca.post(f"/eval/suites/{suite_a}/clone", json={"new_name": "A clone"})
    assert r.status_code in (200, 201), r.text
    clone_a = r.json()["id"]
    set_tenant_context(db, tenants.a)
    runs = generate_matrix_runs(db=db, suite_id=suite_a, base_variant={}, vary={},
                                generate=False, judge=False)
    db.commit()
    run_ids = [r_.id for r_ in runs]

    cb = actor.as_tenant(tenants.b)
    assert all(s["id"] not in (suite_a, clone_a) for s in cb.get("/eval/suites").json())
    assert cb.get(f"/eval/suites/{suite_a}").status_code == 404
    assert cb.post(f"/eval/suites/{suite_a}/items/import",
                   json=[{"question": "inject", "item_type": "unanswerable"}]).status_code == 404
    assert cb.post(f"/eval/suites/{suite_a}/clone", json={"new_name": "steal"}).status_code == 404
    assert cb.get(f"/eval/runs/{run_ids[0]}").status_code == 404

    obs = actor.observer()
    for sid in (suite_a, clone_a):
        assert obs.get(EvalSuite, sid).tenant_id == tenants.a
        items = obs.query(EvalItem).filter(EvalItem.suite_id == sid).all()
        assert len(items) == 2 and all(i.tenant_id == tenants.a for i in items)
    assert all(obs.get(EvalRun, rid).tenant_id == tenants.a for rid in run_ids)
    assert obs.query(EvalItem).filter(EvalItem.question == "inject").count() == 0


def test_eval_results_and_query_records_inherit_run_tenant(db, tenants, fake_embedder, monkeypatch):
    """EvalResult and QueryRecord rows written by an eval run belong to the run's tenant."""
    from evaluation.engine import execute_eval_run
    set_tenant_context(db, tenants.a)
    src = Source(source_type="file", name="kb.txt")
    db.add(src)
    db.flush()
    db.add(Document(source_id=src.id, content="Alpha is the first letter.", title="kb"))
    suite = EvalSuite(name="exec", source_ids=[src.id], suite_hash="")
    db.add(suite)
    db.flush()
    db.add(EvalItem(suite_id=suite.id, position=1, question="What is alpha?",
                    item_type="unanswerable", reviewed=True))
    run = EvalRun(suite_id=suite.id, name="r", variant={"strategy": "lexical"},
                  config_hash="x", generate=False, judge=False, include_unreviewed=True)
    db.add(run)
    db.commit()
    run_id = run.id

    execute_eval_run(db, run_id)

    db.info.pop("tenant_id", None)
    db.expunge_all()
    results = db.query(EvalResult).filter(EvalResult.run_id == run_id).all()
    assert results and all(r.tenant_id == tenants.a for r in results)
    q_ids = [r.query_id for r in results if r.query_id]
    if q_ids:
        assert all(q.tenant_id == tenants.a for q in db.query(QueryRecord).filter(QueryRecord.id.in_(q_ids)))


def test_cleaning_module_two_tenants(db, tenants, no_storage):
    actor = Actor(db)
    ca = actor.as_tenant(tenants.a)
    src = _upload(ca, "people.csv", b"id,name,age\n1,ann,30\n2,,40\n3,cy,\n3,cy,\n", "text/csv")["source_id"]
    assert ca.post(f"/sources/{src}/roles/infer").status_code == 200
    assert ca.put(f"/sources/{src}/roles", json={"roles": {"id": "identifier"}}).status_code == 200
    r = ca.post(f"/sources/{src}/proposals/generate")
    assert r.status_code == 200, r.text

    cb = actor.as_tenant(tenants.b)
    assert cb.post(f"/sources/{src}/roles/infer").status_code == 404
    assert cb.put(f"/sources/{src}/roles", json={"roles": {"id": "free_text"}}).status_code == 404
    assert cb.post(f"/sources/{src}/proposals/generate").status_code == 404
    assert cb.get(f"/sources/{src}/roles").status_code == 404

    obs = actor.observer()
    roles = obs.query(ColumnRole).filter(ColumnRole.source_id == src).all()
    assert roles and all(r.tenant_id == tenants.a for r in roles)
    assert next(r for r in roles if r.column_name == "id").role == "identifier"
    props = obs.query(CleaningProposal).filter(CleaningProposal.source_id == src).all()
    assert all(p.tenant_id == tenants.a for p in props)


def test_document_override_two_tenants(db, tenants, no_storage):
    actor = Actor(db)
    ca = actor.as_tenant(tenants.a)
    src = _upload(ca, "doc.txt", b"Some document body", "text/plain")["source_id"]
    obs = actor.observer()
    doc_id = obs.query(Document.id).filter(Document.source_id == src).scalar()

    ca = actor.as_tenant(tenants.a)
    assert ca.put(f"/documents/{doc_id}/override", json={"title": "A title"}).status_code == 200
    cb = actor.as_tenant(tenants.b)
    assert cb.put(f"/documents/{doc_id}/override", json={"title": "B hijack"}).status_code == 404
    assert cb.get(f"/documents/{doc_id}/override").status_code == 404
    assert cb.delete(f"/documents/{doc_id}/override").status_code == 404

    obs = actor.observer()
    ov = obs.query(DocumentOverride).filter(DocumentOverride.document_id == doc_id).one()
    assert ov.tenant_id == tenants.a and ov.title == "A title"


def test_recommender_module_two_tenants(db, tenants, no_storage, fake_embedder):
    actor = Actor(db)
    ca = actor.as_tenant(tenants.a)
    src = _upload(ca, "kb.txt", b"Knowledge base text for recommendations.", "text/plain")["source_id"]
    r = ca.post("/recommendations", json={"source_ids": [src], "goal": "qa"})
    assert r.status_code == 200, r.text
    rec_id = r.json()["id"]
    assert ca.post(f"/recommendations/{rec_id}/approve").status_code == 200
    r = ca.post(f"/recommendations/{rec_id}/apply?build_index=false")
    assert r.status_code == 200, r.text

    cb = actor.as_tenant(tenants.b)
    assert cb.get(f"/recommendations/{rec_id}").status_code == 404
    assert cb.post(f"/recommendations/{rec_id}/apply?build_index=false").status_code == 404
    assert cb.post("/recommendations", json={"source_ids": [src], "goal": "qa"}).status_code == 404
    assert all(c["recommendation_id"] != rec_id for c in cb.get("/pipeline-configs").json())

    obs = actor.observer()
    assert obs.get(Recommendation, rec_id).tenant_id == tenants.a
    cfgs = obs.query(PipelineConfig).filter(PipelineConfig.recommendation_id == rec_id).all()
    assert len(cfgs) == 2 and all(c.tenant_id == tenants.a for c in cfgs)


def test_doctor_module_two_tenants(db, tenants):
    from evaluation.doctor.engine import apply_finding, run_doctor_analysis, verify_finding
    from fastapi import HTTPException

    set_tenant_context(db, tenants.a)
    suite = EvalSuite(name="doc-suite", source_ids=[], suite_hash="h")
    db.add(suite)
    db.flush()
    run = EvalRun(suite_id=suite.id, name="base", variant={"chunk_size": 800}, config_hash="h",
                  status="completed")
    db.add(run)
    db.commit()

    report = run_doctor_analysis(db, [run.id], tenant_id=tenants.a)
    assert report.tenant_id == tenants.a
    finding = DoctorFinding(report_id=report.id, rule_id="D1", severity="warning", title="t",
                            diagnosis="d", evidence_level="hypothesis", expected_effect="e",
                            cost_note="c", proposed_patch={"chunk_size": 400}, status="approved")
    db.add(finding)
    db.commit()
    assert finding.tenant_id == tenants.a
    run_id, report_id, finding_id = run.id, report.id, finding.id

    # Tenant B cannot analyse, apply or verify tenant A's objects.
    set_tenant_context(db, tenants.b)
    db.expunge_all()
    with pytest.raises(HTTPException) as e1:
        run_doctor_analysis(db, [run_id], tenant_id=tenants.b)
    assert e1.value.status_code == 404
    with pytest.raises(HTTPException) as e2:
        apply_finding(db, finding_id)
    assert e2.value.status_code == 404
    db.rollback()

    set_tenant_context(db, tenants.a)
    db.expunge_all()
    f, cfg = apply_finding(db, finding_id)
    assert cfg.tenant_id == tenants.a
    cfg_id = cfg.id
    f, ver_run = verify_finding(db, finding_id)
    assert ver_run.tenant_id == tenants.a
    ver_run_id = ver_run.id

    db.info.pop("tenant_id", None)
    db.expunge_all()
    assert db.get(DoctorReport, report_id).tenant_id == tenants.a
    assert db.get(PipelineConfig, cfg_id).tenant_id == tenants.a
    assert db.get(EvalRun, ver_run_id).tenant_id == tenants.a


# ─────────────────────────────────────────────────────────────────────────────
# 3. PostgreSQL RLS under locus_app (database layer on its own)
# ─────────────────────────────────────────────────────────────────────────────

def _require_rls_prerequisites(db):
    role = db.execute(text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")).fetchone()
    if role is None:
        pytest.fail("ENVIRONMENT PREREQUISITE MISSING: role 'locus_app' does not exist. "
                    "Run scripts/setup_test_db.py.")
    if role[0]:
        pytest.fail("ENVIRONMENT PREREQUISITE INVALID: role 'locus_app' has BYPASSRLS.")
    missing = [t for t in AFFECTED_TABLES if not db.execute(text(
        "SELECT relrowsecurity FROM pg_class WHERE relname = :t"), {"t": t}).scalar()]
    if missing:
        pytest.fail(f"ENVIRONMENT PREREQUISITE MISSING: RLS not enabled on {missing}.")


def test_rls_locus_app_isolates_affected_tables(db, tenants, no_storage):
    """Seed tenant A rows in every affected table, then query them as locus_app."""
    _require_rls_prerequisites(db)
    from evaluation.doctor.engine import run_doctor_analysis

    # Seed (as superuser with app guard bound to A)
    set_tenant_context(db, tenants.a)
    src = Source(source_type="file", name="rls.csv")
    db.add(src)
    db.flush()
    doc = Document(source_id=src.id, content="x")
    suite = EvalSuite(name="rls", source_ids=[src.id], suite_hash="h")
    for o in (doc, suite):
        db.add(o)
    db.flush()
    item = EvalItem(suite_id=suite.id, position=1, question="q", item_type="unanswerable")
    run = EvalRun(suite_id=suite.id, name="r", variant={}, config_hash="h", status="completed")
    for o in (item, run):
        db.add(o)
    db.flush()
    for o in [
        EvalResult(run_id=run.id, item_id=item.id, status="ok"),
        CleaningProposal(source_id=src.id, base_version=1, kind="drop_duplicates", target="*",
                         severity="low", description="d", impact={}, params={}, status="pending"),
        ColumnRole(source_id=src.id, column_name="c", role="optional", confirmed=False),
        DocumentOverride(document_id=doc.id, title="t"),
        Recommendation(source_ids=[src.id], goal="qa", rules_version="v", data_profile={},
                       pipeline_spec={}, rules_fired=[], rules_not_fired=[], warnings=[], status="proposed"),
        PipelineConfig(name="p", kind="baseline", source_ids=[src.id], spec={}, spec_hash="h", index_runs={}),
    ]:
        db.add(o)
    db.commit()
    run_doctor_analysis(db, [run.id], tenant_id=tenants.a)
    db.commit()
    db.info.pop("tenant_id", None)

    def counts(guc):
        db.execute(text("SET ROLE locus_app"))
        db.execute(text("SELECT set_config('locus.tenant_id', :t, false)"), {"t": str(guc)})
        out = {t: db.execute(text(f"SELECT count(*) FROM {t} WHERE tenant_id = :a"),
                             {"a": tenants.a}).scalar() for t in AFFECTED_TABLES}
        db.rollback()
        db.execute(text("RESET ROLE"))
        return out

    as_a = counts(tenants.a)
    as_b = counts(tenants.b)
    assert all(n > 0 for n in as_a.values()), as_a       # owner sees its rows in every table
    assert all(n == 0 for n in as_b.values()), as_b      # other tenant sees none

    # UPDATE / DELETE / INSERT as tenant B under RLS
    db.execute(text("SET ROLE locus_app"))
    db.execute(text("SELECT set_config('locus.tenant_id', :t, false)"), {"t": str(tenants.b)})
    try:
        upd = db.execute(text("UPDATE eval_suites SET name = 'x' WHERE tenant_id = :a"), {"a": tenants.a}).rowcount
        dele = db.execute(text("DELETE FROM recommendations WHERE tenant_id = :a"), {"a": tenants.a}).rowcount
        assert upd == 0 and dele == 0
        with pytest.raises(Exception) as exc:
            db.execute(text(
                "INSERT INTO eval_suites (tenant_id, name, source_ids, suite_hash) "
                "VALUES (:a, 'smuggled', '{}'::int[], '')"), {"a": tenants.a})
        assert "row-level security" in str(exc.value).lower()
    finally:
        db.rollback()
        db.execute(text("RESET ROLE"))
        db.commit()
