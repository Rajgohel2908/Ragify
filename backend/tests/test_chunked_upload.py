"""Tests for streaming /upload and chunked upload (/upload/init, /chunk, /complete)."""

import io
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


def _auth_client(app, fake_db, tenant_id: int = 1):
    fake_auth = AuthContext(
        user=SimpleNamespace(id=1, email="chunk@test.local", is_platform_admin=False, status="active"),
        tenant=SimpleNamespace(id=tenant_id, name="Default", slug="default"),
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=1, tenant_id=tenant_id),
    )
    app.dependency_overrides[get_current_auth] = lambda: fake_auth
    app.dependency_overrides[get_db] = lambda: fake_db
    return TestClient(app)


def test_chunked_upload_reassembles_and_cleans_temp(monkeypatch, tmp_path):
    import main as main_mod

    monkeypatch.setattr(main_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "set_tenant_context", lambda db, tid: None)
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")

    client = _auth_client(main_mod.app, _make_fake_db())
    try:
        csv_data = b"id,name\n1,alice\n2,bob\n3,charlie\n"
        part1, part2 = csv_data[:16], csv_data[16:]

        init_resp = client.post(
            "/upload/init",
            json={"filename": "big.csv", "total_size": len(csv_data), "content_type": "text/csv"},
        )
        assert init_resp.status_code == 200
        upload_id = init_resp.json()["upload_id"]

        c1 = client.post(
            f"/upload/{upload_id}/chunk",
            files={"chunk": ("big.csv", io.BytesIO(part1), "application/octet-stream")},
            data={"index": "0"},
        )
        assert c1.status_code == 200
        assert c1.json()["received_bytes"] == len(part1)

        c2 = client.post(
            f"/upload/{upload_id}/chunk",
            files={"chunk": ("big.csv", io.BytesIO(part2), "application/octet-stream")},
            data={"index": "1"},
        )
        assert c2.status_code == 200
        assert c2.json()["received_bytes"] == len(csv_data)

        done = client.post(f"/upload/{upload_id}/complete")
        assert done.status_code == 200
        body = done.json()
        assert body["filename"] == "big.csv"
        assert body["format"] == "csv"
        assert body["quality_report"]["row_count"] == 3

        # Chunk metadata and .part files must be cleaned up after completion
        chunk_dir = tmp_path / "chunks"
        assert list(chunk_dir.glob("*")) == []
    finally:
        main_mod.app.dependency_overrides.clear()


def test_chunked_upload_streams_large_file_to_supabase(monkeypatch, tmp_path):
    import main as main_mod

    monkeypatch.setattr(main_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "set_tenant_context", lambda db, tid: None)
    monkeypatch.setattr(main_mod, "SUPABASE_STREAM_THRESHOLD_BYTES", 10)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "ragify")

    streamed = {}

    def fake_post(url, content, headers, timeout):
        # Content is a streaming generator when > SUPABASE_STREAM_THRESHOLD_BYTES
        collected = b"".join(content) if not isinstance(content, (bytes, bytearray)) else bytes(content)
        streamed["url"] = url
        streamed["bytes"] = collected
        streamed["content_length"] = headers.get("Content-Length")
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"Key":"ok"}'
        return resp

    monkeypatch.setattr(storage.httpx, "post", fake_post)

    client = _auth_client(main_mod.app, _make_fake_db())
    try:
        csv_data = b"id,name\n1,alice\n2,bob\n"
        init_resp = client.post("/upload/init", json={"filename": "streamed.csv", "total_size": len(csv_data)})
        assert init_resp.status_code == 200
        upload_id = init_resp.json()["upload_id"]

        client.post(f"/upload/{upload_id}/chunk", files={"chunk": ("streamed.csv", io.BytesIO(csv_data))})
        done = client.post(f"/upload/{upload_id}/complete")
        assert done.status_code == 200
        assert streamed["bytes"] == csv_data
        assert streamed["content_length"] == str(len(csv_data))
        assert list((tmp_path / "chunks").glob("*")) == []
        assert [p for p in tmp_path.iterdir() if p.is_file()] == []
    finally:
        main_mod.app.dependency_overrides.clear()


def test_chunked_upload_rejects_oversize_and_cleans_up(monkeypatch, tmp_path):
    import main as main_mod

    monkeypatch.setattr(main_mod, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "MAX_FILE_SIZE_BYTES", 20)

    client = _auth_client(main_mod.app, _make_fake_db())
    try:
        # Declared oversize rejected at init
        r_init = client.post("/upload/init", json={"filename": "huge.csv", "total_size": 25})
        assert r_init.status_code == 413

        # Undeclared oversize rejected during chunk append and cleaned up
        r_init2 = client.post("/upload/init", json={"filename": "huge.csv"})
        assert r_init2.status_code == 200
        upload_id = r_init2.json()["upload_id"]

        r_chunk = client.post(
            f"/upload/{upload_id}/chunk",
            files={"chunk": ("huge.csv", io.BytesIO(b"x" * 25))},
        )
        assert r_chunk.status_code == 413
        assert list((tmp_path / "chunks").glob("*")) == []
    finally:
        main_mod.app.dependency_overrides.clear()


def test_chunked_upload_tenant_isolation(monkeypatch, tmp_path):
    import main as main_mod

    monkeypatch.setattr(main_mod, "UPLOAD_DIR", tmp_path)

    client_t1 = _auth_client(main_mod.app, _make_fake_db(), tenant_id=1)
    try:
        r_init = client_t1.post("/upload/init", json={"filename": "t1.csv"})
        assert r_init.status_code == 200
        upload_id = r_init.json()["upload_id"]
    finally:
        main_mod.app.dependency_overrides.clear()

    client_t2 = _auth_client(main_mod.app, _make_fake_db(), tenant_id=2)
    try:
        r_chunk = client_t2.post(
            f"/upload/{upload_id}/chunk",
            files={"chunk": ("t1.csv", io.BytesIO(b"a,b\n1,2\n"))},
        )
        assert r_chunk.status_code == 404
    finally:
        main_mod.app.dependency_overrides.clear()
