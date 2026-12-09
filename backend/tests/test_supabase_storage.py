"""Tests for Supabase Storage configuration and /upload integration."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import config
import storage
from auth.dependencies import AuthContext, get_current_auth
from db import get_db
from fastapi.testclient import TestClient


def _make_fake_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    db.begin_nested.return_value.__enter__ = MagicMock(return_value=None)
    db.begin_nested.return_value.__exit__ = MagicMock(return_value=False)

    def _assign_id(obj):
        if getattr(obj, "id", None) is None:
            obj.id = 1

    db.add.side_effect = _assign_id
    return db


def _auth_client(app, fake_db):
    fake_auth = AuthContext(
        user=SimpleNamespace(id=1, email="storage@test.local", is_platform_admin=False, status="active"),
        tenant=SimpleNamespace(id=1, name="Default", slug="default"),
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=1, tenant_id=1),
    )
    app.dependency_overrides[get_current_auth] = lambda: fake_auth
    app.dependency_overrides[get_db] = lambda: fake_db
    return TestClient(app)


def test_storage_configuration_flags(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "ragify")
    assert storage.is_supabase_storage_configured() is False

    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")
    assert storage.is_supabase_storage_configured() is False

    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    assert storage.is_supabase_storage_configured() is True
    assert storage.build_object_key(7, "abc.pdf") == "tenants/7/abc.pdf"


def test_upload_uses_supabase_storage_when_configured(monkeypatch, tmp_path):
    import main as main_mod

    # Dedicated directory: the autouse _isolate_upload_dir fixture creates tmp_path/"uploads",
    # which previously made the "directory is empty" assertion fail.
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setattr(main_mod, "UPLOAD_DIR", store)
    monkeypatch.setattr(main_mod, "set_tenant_context", lambda db, tid: None)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "ragify")

    posted = {}

    def fake_post(url, content, headers, timeout):
        posted["url"] = url
        posted["content"] = content
        posted["headers"] = headers
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"Key":"ragify/tenants/1/test.csv"}'
        return resp

    monkeypatch.setattr(storage.httpx, "post", fake_post)

    client = _auth_client(main_mod.app, _make_fake_db())
    try:
        csv_bytes = b"id,name\n1,alice\n"
        resp = client.post("/upload", files={"file": ("report.csv", csv_bytes, "text/csv")})
        assert resp.status_code == 200
        assert posted["url"].startswith("https://proj.supabase.co/storage/v1/object/ragify/tenants/1/")
        assert posted["url"].endswith(".csv")
        assert posted["content"] == csv_bytes
        assert posted["headers"]["Authorization"] == "Bearer sb_secret_test"
        assert posted["headers"]["apikey"] == "sb_secret_test"
        # Local temp file should be cleaned up once stored in Supabase Storage
        assert list(store.iterdir()) == []
    finally:
        main_mod.app.dependency_overrides.clear()


def test_upload_supabase_failure_returns_502_and_cleans_temp(monkeypatch, tmp_path):
    import main as main_mod

    # Dedicated directory: the autouse _isolate_upload_dir fixture creates tmp_path/"uploads",
    # which previously made the "directory is empty" assertion fail.
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setattr(main_mod, "UPLOAD_DIR", store)
    monkeypatch.setattr(main_mod, "set_tenant_context", lambda db, tid: None)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "ragify")

    def fake_post(url, content, headers, timeout):
        resp = MagicMock()
        resp.status_code = 403
        resp.text = "Invalid key"
        return resp

    monkeypatch.setattr(storage.httpx, "post", fake_post)

    client = _auth_client(main_mod.app, _make_fake_db())
    try:
        resp = client.post("/upload", files={"file": ("report.csv", b"id,name\n1,alice\n", "text/csv")})
        assert resp.status_code == 502
        assert list(store.iterdir()) == []
    finally:
        main_mod.app.dependency_overrides.clear()
