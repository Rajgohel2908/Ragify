"""
Regression tests for Gemini Cloud OCR + existing TXT/DOCX/CSV/PDF parsers,
error/timeout/quota handling, selective OCR on mixed PDFs, partial page failure,
empty OCR, retry without duplicate chunks, and tenant isolation.
"""
import io
import json
import time
import types

import fitz
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth.dependencies import get_current_auth
import config
from db import Base, Chunk, Document, IndexRun, Source, SourceVersion, get_db
from indexing.embedder import FakeEmbedder, set_embedder
import main as main_mod
from parsers import csv_parser, docx_parser, image_parser, pdf_parser, txt_parser
from routers import indexing as indexing_router_mod


@pytest.fixture
def session_factory(monkeypatch, tmp_path):
    db_file = tmp_path / "test_gemini_ocr.db"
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


def _make_png_bytes(fmt="PNG") -> bytes:
    img = Image.new("RGB", (400, 120), color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((20, 40), "Ragify Cloud OCR Test", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    img.close()
    return buf.getvalue()


def _make_client(session_factory, tenant_id: int) -> TestClient:
    app = FastAPI()
    app.include_router(indexing_router_mod.router)
    app.dependency_overrides[get_current_auth] = lambda: types.SimpleNamespace(
        tenant_id=tenant_id, role="owner", user_id=1, is_platform_admin=False
    )

    def override_db():
        d = session_factory()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app, raise_server_exceptions=False)


def _poll(client: TestClient, run_id: int) -> dict:
    for _ in range(200):
        r = client.get(f"/index-runs/{run_id}")
        assert r.status_code == 200
        if r.json()["status"] in ("completed", "failed"):
            return r.json()
        time.sleep(0.05)
    raise AssertionError(f"Run {run_id} timed out")


def _install_fake_gemini(monkeypatch, handler):
    monkeypatch.setattr(config, "OCR_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-fake-key-do-not-leak")
    monkeypatch.setattr(config, "GEMINI_OCR_MAX_RETRIES", 2)

    class _Models:
        def generate_content(self, **kwargs):
            return handler(**kwargs)

    fake_client = types.SimpleNamespace(models=_Models())
    monkeypatch.setattr(image_parser, "_get_genai_client", lambda: fake_client)


def _resp(page_number: int, text: str, status: str = "ok", confidence: float = 95.0):
    payload = json.dumps({
        "page_number": page_number,
        "extracted_text": text,
        "ocr_status": status,
        "confidence": confidence,
    })
    return types.SimpleNamespace(
        text=payload,
        usage_metadata=types.SimpleNamespace(prompt_token_count=300, candidates_token_count=40),
    )


# 1 & 2. TXT, DOCX, CSV parsers remain intact and TXT indexes end-to-end
def test_txt_docx_csv_parsers_and_txt_indexing(tmp_path, session_factory):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("First paragraph about Ragify.\n\nSecond paragraph about indexing.", encoding="utf-8")
    parsed_txt = txt_parser.parse_txt(str(txt_file))
    assert "Ragify" in parsed_txt["full_text"]

    csv_file = tmp_path / "rows.csv"
    csv_file.write_text("id,name\n1,Alpha\n2,Beta\n", encoding="utf-8")
    df = csv_parser.parse_csv(str(csv_file))
    assert len(df) == 2

    import docx as py_docx
    docx_file = tmp_path / "sample.docx"
    d = py_docx.Document()
    d.add_paragraph("DOCX heading and body content.")
    d.save(str(docx_file))
    parsed_docx = docx_parser.parse_docx(str(docx_file))
    assert "DOCX heading" in parsed_docx["full_text"]

    s = session_factory()
    try:
        sid = main_mod._persist_docx(s, file_id=1, filename="notes.txt", parsed=parsed_txt, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r = c.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    final = _poll(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] >= 1


# 3. Selectable PDF makes ZERO Gemini calls
def test_selectable_pdf_never_calls_gemini(tmp_path, monkeypatch):
    calls = {"n": 0}

    def fail_if_called(**kwargs):
        calls["n"] += 1
        raise AssertionError("Gemini must not be called for selectable-text PDFs")

    _install_fake_gemini(monkeypatch, fail_if_called)
    pdf_path = tmp_path / "selectable.pdf"
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((30, 50), "Selectable PDF content with plenty of native text.", fontsize=14)
    doc.save(str(pdf_path))
    doc.close()

    res = pdf_parser.parse_pdf(str(pdf_path))
    assert res["page_count"] == 1
    assert res["page_details"][0]["modality"] == "text"
    assert calls["n"] == 0


# 4, 5, 6, 14. Scanned PDF, Mixed PDF (selective + deduplicated OCR), PNG/JPG -> FastEmbed chunks
def test_gemini_png_jpg_scanned_and_mixed_pdf_pipeline(tmp_path, monkeypatch, session_factory):
    calls = {"n": 0}

    def ok_handler(**kwargs):
        calls["n"] += 1
        return _resp(calls["n"], f"Transcribed Gemini OCR content block {calls['n']} with tables and numbers 12345.")

    _install_fake_gemini(monkeypatch, ok_handler)

    # PNG & JPG
    png = tmp_path / "img.png"
    png.write_bytes(_make_png_bytes("PNG"))
    res_png = image_parser.parse_image(str(png))
    assert res_png["provider"] == "gemini"
    assert res_png["modality"] == "ocr"
    assert "Transcribed Gemini OCR" in res_png["text"]

    jpg = tmp_path / "img.jpg"
    jpg.write_bytes(_make_png_bytes("JPEG"))
    res_jpg = image_parser.parse_image(str(jpg))
    assert res_jpg["provider"] == "gemini"

    # Mixed PDF: page 1 selectable text, page 2 & 3 identical scanned images (deduplicated!)
    calls["n"] = 0
    mixed_pdf = tmp_path / "mixed.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((30, 50), "Native selectable text on page one of mixed PDF.", fontsize=14)
    img_bytes = _make_png_bytes("PNG")
    for _ in range(2):
        pg = doc.new_page(width=400, height=150)
        pg.insert_image(fitz.Rect(10, 10, 390, 140), stream=img_bytes)
    doc.save(str(mixed_pdf))
    doc.close()

    parsed = pdf_parser.parse_pdf(str(mixed_pdf))
    assert parsed["page_count"] == 3
    assert calls["n"] == 1  # page 1 skipped (native text), page 3 deduplicated via page_hash!
    assert parsed["ocr_failed_pages"] == []

    s = session_factory()
    try:
        sid = main_mod._persist_pdf(s, file_id=1, filename="mixed.pdf", parsed=parsed, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] >= 2


# 7. Gemini timeout retries boundedly and sanitizes error
def test_gemini_timeout_retries_and_sanitizes(tmp_path, monkeypatch):
    monkeypatch.setattr(image_parser.time, "sleep", lambda _: None)
    calls = {"n": 0}

    def timeout_handler(**kwargs):
        calls["n"] += 1
        raise TimeoutError("Read timed out; secret key test-fake-key-do-not-leak")

    _install_fake_gemini(monkeypatch, timeout_handler)
    png = tmp_path / "timeout.png"
    png.write_bytes(_make_png_bytes())

    with pytest.raises(image_parser.GeminiOCRError) as exc:
        image_parser.parse_image(str(png))
    assert calls["n"] == 3  # 1 initial + 2 retries
    assert "timed out" in str(exc.value).lower()
    assert "test-fake-key-do-not-leak" not in str(exc.value)


# 8. Gemini quota exhaustion & permanent invalid-request behavior
def test_gemini_quota_and_permanent_invalid_request(tmp_path, monkeypatch):
    monkeypatch.setattr(image_parser.time, "sleep", lambda _: None)
    calls = {"n": 0}

    def invalid_handler(**kwargs):
        calls["n"] += 1
        raise RuntimeError("400 INVALID_ARGUMENT: bad image")

    _install_fake_gemini(monkeypatch, invalid_handler)
    png = tmp_path / "bad.png"
    png.write_bytes(_make_png_bytes())

    with pytest.raises(image_parser.GeminiOCRError) as exc:
        image_parser.parse_image(str(png))
    assert calls["n"] == 1  # never retries permanent 400!
    assert "invalid request" in str(exc.value).lower()

    calls["n"] = 0

    def quota_handler(**kwargs):
        calls["n"] += 1
        raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")

    _install_fake_gemini(monkeypatch, quota_handler)
    with pytest.raises(image_parser.GeminiOCRError) as exc2:
        image_parser.parse_image(str(png))
    assert calls["n"] == 3  # bounded retry on 429/quota
    assert "quota" in str(exc2.value).lower()


# 9 & 10. Partial page failure preserves other pages; retry does not duplicate chunks
def test_partial_page_failure_and_retry_no_duplicate_chunks(tmp_path, monkeypatch, session_factory):
    monkeypatch.setattr(image_parser.time, "sleep", lambda _: None)
    calls = {"n": 0}

    def partial_handler(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("400 INVALID_ARGUMENT on page 1")
        return _resp(2, "Page two extracted cleanly via Gemini OCR for indexing.")

    _install_fake_gemini(monkeypatch, partial_handler)
    pdf_path = tmp_path / "partial.pdf"
    doc = fitz.open()
    for idx in range(2):
        img = Image.new("RGB", (400, 120), color=(255, 255, 255))
        ImageDraw.Draw(img).text((20, 40), f"Unique Page {idx + 1}", fill=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        pg = doc.new_page(width=400, height=150)
        pg.insert_image(fitz.Rect(10, 10, 390, 140), stream=buf.getvalue())
    doc.save(str(pdf_path))
    doc.close()

    parsed = pdf_parser.parse_pdf(str(pdf_path))
    assert parsed["ocr_failed_pages"] == [1]
    assert parsed["page_details"][0]["modality"] == "ocr_failed"
    assert parsed["page_details"][1]["modality"] == "ocr"

    s = session_factory()
    try:
        sid = main_mod._persist_pdf(s, file_id=1, filename="partial.pdf", parsed=parsed, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r1 = c.post(f"/sources/{sid}/index", json={})
    f1 = _poll(c, r1.json()["id"])
    assert f1["status"] == "completed"
    assert f1["chunk_count"] == 1

    # Re-indexing creates a new run without duplicating chunks within the run
    r2 = c.post(f"/sources/{sid}/index", json={})
    f2 = _poll(c, r2.json()["id"])
    assert f2["status"] == "completed"
    assert f2["chunk_count"] == 1


# 11 & 12. Empty OCR response fails indexing & Tenant A/B isolation
def test_empty_ocr_fails_indexing_and_tenant_isolation(tmp_path, monkeypatch, session_factory):
    _install_fake_gemini(monkeypatch, lambda **kwargs: _resp(1, "", status="empty", confidence=0.0))
    png = tmp_path / "empty.png"
    png.write_bytes(_make_png_bytes())

    parsed = image_parser.parse_image(str(png))
    assert parsed["text"] == ""
    assert parsed["modality"] == "ocr_low_confidence"

    s = session_factory()
    try:
        sid = main_mod._persist_image(s, file_id=1, filename="empty.png", parsed=parsed, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
    finally:
        s.close()

    c1 = _make_client(session_factory, 1)
    c2 = _make_client(session_factory, 2)
    r = c1.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    final = _poll(c1, r.json()["id"])
    assert final["status"] == "failed"
    assert final["chunk_count"] == 0

    assert c2.post(f"/sources/{sid}/index", json={}).status_code == 404
    assert c2.get(f"/index-runs/{final['id']}").status_code == 404


def test_upload_defers_scanned_pdf_ocr_to_async_indexing_worker(tmp_path, monkeypatch, session_factory):
    """
    Upload must NOT block on Gemini OCR for scanned PDFs:
    1. _process_uploaded_file stores PDF, returns ocr_pending without calling Gemini.
    2. Async POST /sources/{id}/index runs Gemini OCR in background worker and indexes chunks.
    3. Re-indexing does not re-OCR already-completed pages.
    """
    calls = {"n": 0}

    def ok_handler(**kwargs):
        calls["n"] += 1
        return _resp(calls["n"], f"Deferred worker OCR content for page {calls['n']} with enough text.")

    _install_fake_gemini(monkeypatch, ok_handler)
    monkeypatch.setattr(main_mod, "is_supabase_storage_configured", lambda: False)

    pdf_path = tmp_path / "deferred_scanned.pdf"
    doc = fitz.open()
    for page_idx in range(2):
        img = Image.new("RGB", (400, 120), color=(255, 255, 255))
        ImageDraw.Draw(img).text((20, 40), f"Unique Deferred Page {page_idx + 1}", fill=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        pg = doc.new_page(width=400, height=150)
        pg.insert_image(fitz.Rect(10, 10, 390, 140), stream=buf.getvalue())
    doc.save(str(pdf_path))
    doc.close()

    s = session_factory()
    try:
        resp = main_mod._process_uploaded_file(
            disk_path=pdf_path,
            disk_filename=pdf_path.name,
            cleaned_filename="deferred_scanned.pdf",
            fmt="pdf",
            content_type="application/pdf",
            tenant_id=1,
            db=s,
            total_size=pdf_path.stat().st_size,
        )
        body = json.loads(resp.body.decode("utf-8"))
        assert body["status"] == "ocr_pending"
        assert body["ocr_pending_pages"] == 2
        assert calls["n"] == 0  # Zero Gemini calls during upload!
        sid = body["source_id"]
        pending_docs = s.query(Document).filter(Document.source_id == sid).all()
        assert [d.modality for d in pending_docs] == ["ocr_pending", "ocr_pending"]
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r1 = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r1.status_code == 202
    f1 = _poll(c, r1.json()["id"])
    assert f1["status"] == "completed"
    assert f1["chunk_count"] == 2
    assert calls["n"] == 2  # Both pages OCR'd in background worker!

    # Re-indexing must NOT re-call Gemini for already-completed pages
    r2 = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r2.status_code == 202
    f2 = _poll(c, r2.json()["id"])
    assert f2["status"] == "completed"
    assert f2["chunk_count"] == 2
    assert calls["n"] == 2


def test_vector_outlined_pdf_triggers_deferred_ocr_while_blank_page_skips(
    tmp_path, monkeypatch, session_factory
):
    """
    PDFs with vector-outlined text (drawings, no raster images, <20 selectable chars)
    must trigger deferred OCR instead of failing with NoExtractableText, while genuinely
    blank pages (no text, no images, no drawings) skip OCR.
    """
    calls = {"n": 0}

    def ok_handler(**kwargs):
        calls["n"] += 1
        return _resp(calls["n"], "Vector-outlined university exam schedule extracted via OCR.")

    _install_fake_gemini(monkeypatch, ok_handler)
    monkeypatch.setattr(main_mod, "is_supabase_storage_configured", lambda: False)

    pdf_path = tmp_path / "vector_outlined.pdf"
    doc = fitz.open()
    # Page 1: vector drawings (no raster image, no selectable text)
    p1 = doc.new_page(width=400, height=150)
    shape = p1.new_shape()
    shape.draw_rect(fitz.Rect(20, 20, 380, 120))
    shape.finish(color=(0, 0, 0), width=2)
    shape.commit()
    # Page 2: genuinely blank page
    doc.new_page(width=400, height=150)
    doc.save(str(pdf_path))
    doc.close()

    s = session_factory()
    try:
        resp = main_mod._process_uploaded_file(
            disk_path=pdf_path,
            disk_filename=pdf_path.name,
            cleaned_filename="vector_outlined.pdf",
            fmt="pdf",
            content_type="application/pdf",
            tenant_id=1,
            db=s,
            total_size=pdf_path.stat().st_size,
        )
        body = json.loads(resp.body.decode("utf-8"))
        assert body["status"] == "ocr_pending"
        assert body["ocr_pending_pages"] == 1
        sid = body["source_id"]
        docs = s.query(Document).filter(Document.source_id == sid).order_by(Document.page_number).all()
        assert [d.modality for d in docs] == ["ocr_pending", "text"]
    finally:
        s.close()

    c = _make_client(session_factory, 1)
    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] == 1
    assert calls["n"] == 1


