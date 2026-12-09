"""
Upload integrity regression tests that REQUIRE PostgreSQL (local ragstudio_test only).

SQLite accepts NUL characters, so the production failure (JSONB rejecting \\u0000)
can only be reproduced here. The conftest guard guarantees the URL is a local
ragstudio_test database before any of this runs.
"""

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DataError

import config
from auth.dependencies import AuthContext, get_current_auth
from db import Document, FileRecord, QualityReport, Source, safe_json

pytestmark = pytest.mark.pg

SECOND_TENANT_SLUG = "upload-integrity-tenant-b"


@pytest.fixture
def no_storage(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")


@pytest.fixture
def second_tenant(db):
    row = db.execute(text(
        "INSERT INTO tenants (name, slug, plan, status, limits, created_at) "
        "VALUES ('Upload Integrity B', :slug, 'free', 'active', '{}'::jsonb, NOW()) "
        "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id"
    ), {"slug": SECOND_TENANT_SLUG}).scalar()
    db.commit()
    return row


@pytest.fixture
def cleanup_files(db):
    names = []
    yield names
    db.rollback()
    if names:
        # FKs to files are not ON DELETE CASCADE: remove dependants first.
        # Deleting sources cascades to documents / records / source_versions / space_sources.
        ids = [r[0] for r in db.execute(
            text("SELECT id FROM files WHERE filename = ANY(:n)"), {"n": names})]
        if ids:
            db.execute(text("DELETE FROM sources WHERE file_id = ANY(:ids)"), {"ids": ids})
            db.execute(text("DELETE FROM quality_reports WHERE file_id = ANY(:ids)"), {"ids": ids})
            db.execute(text("DELETE FROM files WHERE id = ANY(:ids)"), {"ids": ids})
        db.commit()


def _client_for(tenant_id):
    import main as main_mod
    auth = AuthContext(
        user=SimpleNamespace(id=tenant_id, email=f"t{tenant_id}@test.local", is_platform_admin=False, status="active"),
        tenant=SimpleNamespace(id=tenant_id, name=f"T{tenant_id}", slug=f"t{tenant_id}"),
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=tenant_id, tenant_id=tenant_id),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: auth
    return TestClient(main_mod.app)


def _unique(name):
    return f"{uuid.uuid4().hex[:8]}-{name}"


def test_postgres_jsonb_rejects_raw_nul_control(db):
    """Control: proves the original failure mode exists on PostgreSQL."""
    payload = json.dumps({"preview": "R\x00e\x00l\x00"})
    assert "\\u0000" in payload
    with pytest.raises(DataError):
        db.execute(text("SELECT CAST(:j AS jsonb)"), {"j": payload})
    db.rollback()


def test_safe_json_output_is_accepted_by_jsonb(db):
    payload = json.dumps(safe_json({"preview": "R\x00e\x00l\x00", "k\x00": ["\x00x"]}))
    value = db.execute(text("SELECT CAST(:j AS jsonb)"), {"j": payload}).scalar()
    assert value == {"preview": "Rel", "k": ["x"]}


@pytest.mark.parametrize("raw", [
    b"\xff\xfe" + "Release notes — Café 🚀".encode("utf-16-le"),
    b"\xfe\xff" + "Release notes — Café 🚀".encode("utf-16-be"),
    b"\xef\xbb\xbf" + "Release notes — Café 🚀".encode("utf-8"),
    ("x" * 350 + "\x00late").encode("utf-8"),
])
def test_txt_upload_persists_to_postgres(db, no_storage, cleanup_files, raw):
    name = _unique("relse details.txt")
    cleanup_files.append(name)
    resp = _client_for(1).post("/upload", files={"file": (name, raw, "text/plain")})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["source_id"] is not None

    report = db.query(QualityReport).filter(QualityReport.file_id == body["file_id"]).one()
    assert "\x00" not in report.report["preview"]
    doc = db.query(Document).filter(Document.source_id == body["source_id"]).one()
    assert "\x00" not in doc.content
    assert doc.tenant_id == 1


def test_two_tenants_on_postgres(db, no_storage, cleanup_files, second_tenant):
    import main as main_mod
    bodies = {}
    for tid in (1, second_tenant):
        name = _unique(f"tenant{tid}.txt")
        cleanup_files.append(name)
        resp = _client_for(tid).post("/upload", files={"file": (name, b"tenant text", "text/plain")})
        assert resp.status_code == 200, resp.text
        bodies[tid] = resp.json()
        main_mod.app.dependency_overrides.pop(get_current_auth, None)

    # Verify as an unscoped observer: the shared test session is still bound to the
    # last uploading tenant, and the tenant guard would (correctly) hide the other's rows.
    db.info.pop("tenant_id", None)
    for tid, body in bodies.items():
        assert db.get(FileRecord, body["file_id"]).tenant_id == tid
        assert db.get(Source, body["source_id"]).tenant_id == tid
        docs = db.query(Document).filter(Document.source_id == body["source_id"]).all()
        assert docs and all(d.tenant_id == tid for d in docs)


def test_rls_hides_other_tenant_documents(db, no_storage, cleanup_files, second_tenant):
    """With a NOBYPASSRLS role, tenant B cannot see tenant 1's uploaded document."""
    has_role = db.execute(text(
        "SELECT 1 FROM pg_roles WHERE rolname = 'locus_app' AND NOT rolbypassrls"
    )).scalar()
    rls_on = db.execute(text(
        "SELECT relrowsecurity FROM pg_class WHERE relname = 'documents'"
    )).scalar()
    # Never skip silently: a missing role/policy means isolation is NOT verified.
    if not has_role:
        pytest.fail(
            "ENVIRONMENT PREREQUISITE MISSING: role 'locus_app' (NOBYPASSRLS) does not exist in the "
            "local cluster. Run scripts/setup_test_db.py (applies migrations/013_tenants_rls.sql)."
        )
    if not rls_on:
        pytest.fail(
            "ENVIRONMENT PREREQUISITE MISSING: row level security is not enabled on 'documents' in "
            "ragstudio_test. Run scripts/setup_test_db.py to apply all migrations."
        )

    name = _unique("rls.txt")
    cleanup_files.append(name)
    resp = _client_for(1).post("/upload", files={"file": (name, b"tenant one only", "text/plain")})
    assert resp.status_code == 200, resp.text
    sid = resp.json()["source_id"]

    try:
        db.execute(text("SET ROLE locus_app"))
        db.execute(text("SELECT set_config('locus.tenant_id', :t, false)"), {"t": str(second_tenant)})
        seen_by_b = db.execute(text("SELECT count(*) FROM documents WHERE source_id = :s"), {"s": sid}).scalar()
        db.execute(text("SELECT set_config('locus.tenant_id', '1', false)"))
        seen_by_1 = db.execute(text("SELECT count(*) FROM documents WHERE source_id = :s"), {"s": sid}).scalar()
    finally:
        db.rollback()
        db.execute(text("RESET ROLE"))
        db.execute(text("SELECT set_config('locus.tenant_id', '', false)"))
        db.commit()
    assert seen_by_b == 0
    assert seen_by_1 == 1


def test_failed_persistence_rolls_back_on_postgres(db, no_storage, cleanup_files, monkeypatch):
    import main as main_mod

    def boom(db_, file_id, filename, parsed, *, tenant_id):
        db_.add(Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id))
        db_.flush()
        raise RuntimeError("simulated")

    monkeypatch.setattr(main_mod, "_persist_docx", boom)
    name = _unique("fail.txt")
    cleanup_files.append(name)
    resp = _client_for(1).post("/upload", files={"file": (name, b"text", "text/plain")})
    assert resp.status_code == 500
    db.rollback()
    assert db.execute(text("SELECT count(*) FROM files WHERE filename = :n"), {"n": name}).scalar() == 0
    assert db.execute(text("SELECT count(*) FROM sources WHERE name = :n"), {"n": name}).scalar() == 0
