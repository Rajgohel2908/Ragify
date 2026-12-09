"""
Upload integrity regression tests (no PostgreSQL required).

Covers:
  - TXT encoding detection: UTF-8, UTF-8 BOM, UTF-16 LE, UTF-16 BE, BOM-less fallback
  - NUL removal (including NULs after position 300) with Unicode preserved
  - Tenant ownership of every row created by an upload (two independent tenants)
  - Failed content persistence => HTTP 500, full rollback, local file + storage cleanup
  - Never a 200 with source_id=null
  - Existing PDF / DOCX / CSV / image upload behaviour

PostgreSQL-specific behaviour (JSONB \\u0000 rejection) lives in
tests/test_upload_integrity_pg.py.
"""

import io
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import config
import storage
from auth.dependencies import AuthContext, get_current_auth
from db import Document, FileRecord, QualityReport, Record, Source, SourceVersion, safe_json
from parsers.txt_parser import decode_text_bytes, detect_encoding, strip_nul, strip_nul_deep

UNICODE_SAMPLE = "Release notes — Café, naïve, 日本語, Ελληνικά, emoji 🚀\nSecond line."


# ─────────────────────────────────────────────────────────────────────────────
# Unit: decoding
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, expected_encoding", [
    (UNICODE_SAMPLE.encode("utf-8"), "utf-8"),
    (b"\xef\xbb\xbf" + UNICODE_SAMPLE.encode("utf-8"), "utf-8-sig"),
    (b"\xff\xfe" + UNICODE_SAMPLE.encode("utf-16-le"), "utf-16-le"),
    (b"\xfe\xff" + UNICODE_SAMPLE.encode("utf-16-be"), "utf-16-be"),
    (UNICODE_SAMPLE.encode("utf-16"), "utf-16-le" if UNICODE_SAMPLE.encode("utf-16")[:2] == b"\xff\xfe" else "utf-16-be"),
])
def test_decode_detects_encoding_and_preserves_unicode(raw, expected_encoding):
    text, enc = decode_text_bytes(raw)
    assert enc == expected_encoding
    assert text == UNICODE_SAMPLE           # BOM removed, Unicode intact
    assert "\x00" not in text
    assert "﻿" not in text


def test_bomless_invalid_utf8_falls_back_with_replacement():
    text, enc = decode_text_bytes(b"abc \xff\xfe-not-a-bom-at-start def")
    assert enc == "utf-8"
    assert text.startswith("abc ")
    assert "�" in text


def test_bomless_utf16_is_made_safe():
    """Without a BOM we fall back to UTF-8; NULs are stripped so storage cannot fail."""
    text, enc = decode_text_bytes("plain ascii".encode("utf-16-le"))
    assert enc == "utf-8"
    assert "\x00" not in text
    assert text == "plain ascii"


def test_nul_after_position_300_is_removed():
    body = ("a" * 350) + "\x00tail\x00" + ("b" * 10)
    text, _ = decode_text_bytes(body.encode("utf-8"))
    assert "\x00" not in text
    assert text == ("a" * 350) + "tail" + ("b" * 10)


def test_detect_encoding_empty():
    assert detect_encoding(b"") == "utf-8"
    assert decode_text_bytes(b"") == ("", "utf-8")


def test_strip_helpers_and_safe_json():
    assert strip_nul("a\x00b") == "ab"
    assert strip_nul("日本\x00語") == "日本語"
    nested = {"k\x00": ["v\x00", {"x": "y\x00"}], "n": 1, "t": ("a\x00",)}
    assert strip_nul_deep(nested) == {"k": ["v", {"x": "y"}], "n": 1, "t": ("a",)}
    assert safe_json({"preview": "x\x00y", "list": ["\x00"], "k\x00": 1}) == {"preview": "xy", "list": [""], "k": 1}


def test_strip_nul_dataframe():
    import pandas as pd
    import main as main_mod
    df = pd.DataFrame({"na\x00me": ["al\x00ice", "bob"], "n": [1, 2]})
    out = main_mod._strip_nul_dataframe(df)
    assert list(out.columns) == ["name", "n"]
    assert out["name"].tolist() == ["alice", "bob"]
    assert out["n"].tolist() == [1, 2]


def test_describe_persist_error_omits_bound_parameters():
    """Logged persistence errors must not include document contents."""
    import main as main_mod
    from sqlalchemy.exc import DataError

    secret = "CONFIDENTIAL-DOCUMENT-TEXT"
    orig = Exception("unsupported Unicode escape sequence")
    exc = DataError("INSERT INTO documents (content) VALUES (%(content)s)", {"content": secret}, orig)
    assert secret in str(exc)               # SQLAlchemy would leak it...
    described = main_mod._describe_persist_error(exc)
    assert secret not in described          # ...our log line does not.
    assert "DataError" in described


# ─────────────────────────────────────────────────────────────────────────────
# Endpoint tests on the SQLite `db` fixture (real ORM, real transactions)
# ─────────────────────────────────────────────────────────────────────────────

def _client_for(tenant_id: int):
    import main as main_mod
    fake_auth = AuthContext(
        user=SimpleNamespace(id=tenant_id, email=f"t{tenant_id}@test.local", is_platform_admin=False, status="active"),
        tenant=SimpleNamespace(id=tenant_id, name=f"T{tenant_id}", slug=f"t{tenant_id}"),
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=tenant_id, tenant_id=tenant_id),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: fake_auth
    return TestClient(main_mod.app)


@pytest.fixture
def no_storage(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")


def _upload(client, name, data, mime="text/plain"):
    return client.post("/upload", files={"file": (name, data, mime)})


@pytest.mark.parametrize("name, raw", [
    ("utf8.txt", UNICODE_SAMPLE.encode("utf-8")),
    ("utf8bom.txt", b"\xef\xbb\xbf" + UNICODE_SAMPLE.encode("utf-8")),
    ("relse details.txt", b"\xff\xfe" + UNICODE_SAMPLE.encode("utf-16-le")),   # the production failure
    ("utf16be.txt", b"\xfe\xff" + UNICODE_SAMPLE.encode("utf-16-be")),
])
def test_txt_upload_all_encodings_persist(db, no_storage, name, raw):
    client = _client_for(1)
    resp = _upload(client, name, raw)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["source_id"] is not None
    assert "\x00" not in body["quality_report"]["preview"]
    assert body["quality_report"]["preview"].startswith("Release notes — Café")

    doc = db.query(Document).filter(Document.source_id == body["source_id"]).one()
    assert doc.content == UNICODE_SAMPLE
    assert doc.tenant_id == 1


def test_txt_upload_nul_after_position_300(db, no_storage):
    client = _client_for(1)
    raw = (("x" * 350) + "\x00\x00end").encode("utf-8")
    resp = _upload(client, "late_nul.txt", raw)
    assert resp.status_code == 200, resp.text
    sid = resp.json()["source_id"]
    assert sid is not None
    doc = db.query(Document).filter(Document.source_id == sid).one()
    assert "\x00" not in doc.content
    assert doc.content.endswith("end")


def test_two_tenants_own_their_rows(db, no_storage):
    """Every row created by an upload belongs to the uploading tenant (no default of 1)."""
    import main as main_mod
    results = {}
    for tid in (2, 3):
        client = _client_for(tid)
        t = _upload(client, f"t{tid}.txt", f"tenant {tid} text".encode("utf-8"))
        c = _upload(client, f"t{tid}.csv", b"id,name\n1,a\n2,b\n", "text/csv")
        assert t.status_code == 200 and c.status_code == 200, (t.text, c.text)
        results[tid] = (t.json(), c.json())
        main_mod.app.dependency_overrides.pop(get_current_auth, None)

    # Verify as an unscoped observer: the shared test session is still bound to the
    # last uploading tenant, and the tenant guard would (correctly) hide the other's rows.
    db.info.pop("tenant_id", None)
    for tid, (t, c) in results.items():
        for body in (t, c):
            assert db.get(FileRecord, body["file_id"]).tenant_id == tid
            assert db.query(QualityReport).filter(QualityReport.file_id == body["file_id"]).one().tenant_id == tid
            assert db.get(Source, body["source_id"]).tenant_id == tid
        docs = db.query(Document).filter(Document.source_id == t["source_id"]).all()
        assert docs and all(d.tenant_id == tid for d in docs)
        recs = db.query(Record).filter(Record.source_id == c["source_id"]).all()
        assert len(recs) == 2 and all(r.tenant_id == tid for r in recs)
        svs = db.query(SourceVersion).filter(SourceVersion.source_id == c["source_id"]).all()
        assert svs and all(v.tenant_id == tid for v in svs)

    # nothing leaked into the default tenant
    assert db.query(Document).filter(Document.tenant_id == 1).count() == 0
    assert db.query(Record).filter(Record.tenant_id == 1).count() == 0


def test_child_rows_inherit_source_tenant_when_not_given(db):
    """Legacy callers that omit tenant_id get the parent source's tenant, not 1."""
    src = Source(tenant_id=5, source_type="file", name="legacy")
    db.add(src)
    db.flush()
    doc = Document(source_id=src.id, content="x")
    rec = Record(source_id=src.id, row_index=0, data={})
    sv = SourceVersion(source_id=src.id, version_no=1)
    db.add_all([doc, rec, sv])
    db.flush()
    assert (doc.tenant_id, rec.tenant_id, sv.tenant_id) == (5, 5, 5)
    db.rollback()


def test_failed_document_persistence_rolls_back_and_cleans_up(db, monkeypatch, tmp_path):
    """A content-persistence failure returns 500, stores nothing, and removes file + object."""
    import main as main_mod

    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setattr(main_mod, "UPLOAD_DIR", store)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "ragify")
    posted, deleted = [], []

    def fake_post(url, content, headers, timeout):
        posted.append(url)
        return MagicMock(status_code=200, text="{}")

    def fake_delete(url, headers, timeout):
        deleted.append(url)
        return MagicMock(status_code=200, text="")

    monkeypatch.setattr(storage.httpx, "post", fake_post)
    monkeypatch.setattr(storage.httpx, "delete", fake_delete)

    def boom(db_, file_id, filename, parsed, *, tenant_id):
        src = Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id)
        db_.add(src)
        db_.flush()
        raise RuntimeError("simulated document insert failure")

    monkeypatch.setattr(main_mod, "_persist_docx", boom)

    before = (db.query(FileRecord).count(), db.query(QualityReport).count(), db.query(Source).count())
    client = _client_for(1)
    resp = _upload(client, "fail.txt", b"some text")
    assert resp.status_code == 500
    detail = resp.json()["detail"]
    assert detail.startswith("Failed to save uploaded document. No data was stored. Reference: ")
    assert len(detail.rsplit(" ", 1)[-1]) == 12      # correlation id, also present in the log line
    assert "simulated" not in resp.text

    after = (db.query(FileRecord).count(), db.query(QualityReport).count(), db.query(Source).count())
    assert after == before                       # full rollback
    assert len(posted) == 1 and deleted == posted   # stored object removed
    assert list(store.iterdir()) == []        # local file removed


def test_failed_persistence_without_storage_removes_local_file(db, no_storage, monkeypatch, tmp_path):
    import main as main_mod
    store = tmp_path / "store"
    store.mkdir()
    monkeypatch.setattr(main_mod, "UPLOAD_DIR", store)

    def boom(*a, **kw):
        raise RuntimeError("simulated")

    monkeypatch.setattr(main_mod, "_persist_structured", boom)
    resp = _upload(_client_for(1), "fail.csv", b"id\n1\n", "text/csv")
    assert resp.status_code == 500
    assert list(store.iterdir()) == []
    assert db.query(FileRecord).count() == 0


def test_never_success_with_null_source_id(db, no_storage, monkeypatch):
    import main as main_mod
    monkeypatch.setattr(main_mod, "_persist_docx",
                        lambda *a, **kw: None)
    resp = _upload(_client_for(1), "null.txt", b"hello")
    assert resp.status_code == 500
    assert db.query(FileRecord).count() == 0


# ─────────────────────────────────────────────────────────────────────────────
# Existing formats keep working
# ─────────────────────────────────────────────────────────────────────────────

def test_pdf_upload_still_works(db, no_storage):
    import fitz
    pdf = fitz.open()
    for i in range(2):
        page = pdf.new_page()
        page.insert_text((72, 72), f"Page {i + 1} body text for the regression test.")
    data = pdf.tobytes()
    pdf.close()

    resp = _upload(_client_for(4), "doc.pdf", data, "application/pdf")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["quality_report"]["page_count"] == 2
    docs = db.query(Document).filter(Document.source_id == body["source_id"]).all()
    assert len(docs) == 2 and all(d.tenant_id == 4 for d in docs)


def test_docx_upload_still_works(db, no_storage):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    d.add_paragraph("First paragraph — Unicode ✓")
    d.add_paragraph("Second paragraph")
    buf = io.BytesIO()
    d.save(buf)

    resp = _upload(_client_for(4), "doc.docx", buf.getvalue(),
                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert resp.status_code == 200, resp.text
    doc = db.query(Document).filter(Document.source_id == resp.json()["source_id"]).one()
    assert "Unicode ✓" in doc.content and doc.tenant_id == 4


def test_csv_upload_still_works(db, no_storage):
    resp = _upload(_client_for(4), "data.csv", b"id,name\n1,alice\n2,bob\n3,carol\n", "text/csv")
    assert resp.status_code == 200, resp.text
    recs = db.query(Record).filter(Record.source_id == resp.json()["source_id"]).all()
    assert len(recs) == 3 and all(r.tenant_id == 4 for r in recs)


def test_image_upload_still_works(db, no_storage, monkeypatch):
    import main as main_mod
    monkeypatch.setattr(main_mod, "parse_image", lambda path: {
        "text": "OCR text\x00 from image", "modality": "ocr", "confidence": 91.5, "warnings": [],
    })
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    resp = _upload(_client_for(4), "scan.png", png, "image/png")
    assert resp.status_code == 200, resp.text
    doc = db.query(Document).filter(Document.source_id == resp.json()["source_id"]).one()
    assert doc.content == "OCR text from image"
    assert doc.extraction_confidence == 91.5 and doc.tenant_id == 4
