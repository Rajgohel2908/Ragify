"""
Regression tests for OCR resilience, PDF selectable-text vs scanned-page fallback,
missing Tesseract diagnostics, partial page failures, and async indexing status/chunk counts.
"""
import io
import time
import types

import fitz
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth.dependencies import get_current_auth
from db import Base, Chunk, Document, IndexRun, Source, SourceVersion, get_db
from indexing.embedder import FakeEmbedder, set_embedder
import main as main_mod
from parsers import image_parser, pdf_parser
from routers import indexing as indexing_router_mod


@pytest.fixture
def session_factory(monkeypatch, tmp_path):
    db_file = tmp_path / "test_ocr_res.db"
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


def _make_png_bytes(width=120, height=40) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_with_pages(tmp_path, name: str, pages_spec: list) -> str:
    """
    pages_spec: list of ("text", "...") or ("image", png_bytes)
    """
    path = tmp_path / name
    doc = fitz.open()
    for kind, payload in pages_spec:
        page = doc.new_page(width=400, height=200)
        if kind == "text":
            page.insert_text((20, 50), payload, fontsize=12)
        elif kind == "image":
            page.insert_image(fitz.Rect(10, 10, 200, 100), stream=payload)
    doc.save(str(path))
    doc.close()
    return str(path)


def _mock_tesseract_ok(monkeypatch, text_by_call=None):
    calls = {"n": 0}
    monkeypatch.setattr(
        image_parser,
        "get_ocr_status",
        lambda: {"available": True, "provider": "tesseract", "tesseract": {"available": True, "version": "5.3.0", "path": "/usr/bin/tesseract"}, "rapidocr": True},
    )
    monkeypatch.setattr(image_parser, "_resolve_ocr_provider", lambda: "tesseract")
    monkeypatch.setattr(pdf_parser, "_tesseract_available", lambda: True)

    def fake_image_to_data(img, output_type=None):
        idx = calls["n"]
        calls["n"] += 1
        if text_by_call is not None:
            txt = text_by_call(idx)
        else:
            txt = "Extracted OCR text from image document for indexing pipeline verification."
        words = txt.split()
        return {"text": words, "conf": ["92"] * len(words)}

    monkeypatch.setattr(image_parser.pytesseract, "image_to_data", fake_image_to_data)
    return calls


def _mock_tesseract_missing(monkeypatch):
    monkeypatch.setattr(
        image_parser,
        "get_ocr_status",
        lambda: {"available": False, "provider": None, "tesseract": {"available": False, "version": None, "path": None}, "rapidocr": False},
    )
    monkeypatch.setattr(image_parser, "_resolve_ocr_provider", lambda: None)
    monkeypatch.setattr(pdf_parser, "_tesseract_available", lambda: False)


def _make_client(session_factory) -> TestClient:
    app = FastAPI()
    app.include_router(indexing_router_mod.router)
    app.dependency_overrides[get_current_auth] = lambda: types.SimpleNamespace(
        tenant_id=1, role="owner", user_id=1, is_platform_admin=False
    )

    def override_db():
        d = session_factory()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app, raise_server_exceptions=False)


def _poll_run(client: TestClient, run_id: int) -> dict:
    for _ in range(100):
        r = client.get(f"/index-runs/{run_id}")
        assert r.status_code == 200
        if r.json()["status"] in ("completed", "failed"):
            return r.json()
        time.sleep(0.05)
    raise AssertionError(f"Run {run_id} timed out")


# 1. PNG OCR with Tesseract available
def test_png_ocr_with_tesseract_available(tmp_path, monkeypatch):
    _mock_tesseract_ok(monkeypatch)
    png_path = tmp_path / "00_cover_tokens_components.png"
    png_path.write_bytes(_make_png_bytes())

    res = image_parser.parse_image(str(png_path))
    assert res["modality"] == "ocr"
    assert res["confidence"] == 92.0
    assert "Extracted OCR text" in res["text"]


# 2. Scanned PDF OCR
def test_scanned_pdf_ocr(tmp_path, monkeypatch):
    _mock_tesseract_ok(monkeypatch)
    pdf_path = _make_pdf_with_pages(tmp_path, "scanned.pdf", [("image", _make_png_bytes())])

    res = pdf_parser.parse_pdf(pdf_path)
    assert res["page_count"] == 1
    assert res["ocr_failed_pages"] == []
    assert res["page_details"][0]["modality"] == "ocr"
    assert "Extracted OCR text" in res["pages"][0]


# 3. PDF with selectable text without requiring OCR
def test_selectable_text_pdf_does_not_require_tesseract(tmp_path, monkeypatch):
    _mock_tesseract_missing(monkeypatch)
    pdf_path = _make_pdf_with_pages(
        tmp_path,
        "text_only.pdf",
        [("text", "Selectable text PDF page one with more than twenty characters.")],
    )

    res = pdf_parser.parse_pdf(pdf_path)
    assert res["page_count"] == 1
    assert res["ocr_failed_pages"] == []
    assert res["page_details"][0]["modality"] == "text"
    assert "Selectable text PDF" in res["pages"][0]


# 4. Missing Tesseract executable
def test_missing_tesseract_raises_503_on_png_and_marks_scanned_pdf_failed(tmp_path, monkeypatch):
    _mock_tesseract_missing(monkeypatch)
    png_path = tmp_path / "missing_tess.png"
    png_path.write_bytes(_make_png_bytes())

    with pytest.raises(HTTPException) as exc:
        image_parser.parse_image(str(png_path))
    assert exc.value.status_code == 503
    assert "No OCR engine is available" in exc.value.detail

    pdf_path = _make_pdf_with_pages(tmp_path, "scanned_missing.pdf", [("image", _make_png_bytes())])
    pdf_res = pdf_parser.parse_pdf(pdf_path)
    assert pdf_res["ocr_failed_pages"] == [1]
    assert pdf_res["page_details"][0]["modality"] == "ocr_failed"


# 5. OCR failure on one page while other pages remain processable
def test_ocr_failure_on_one_page_preserves_other_pages(tmp_path, monkeypatch):
    def selective_ocr(call_idx: int) -> str:
        if call_idx == 0:
            raise RuntimeError("corrupt page image")
        return "Recovered text from scanned page two with sufficient length."

    _mock_tesseract_ok(monkeypatch, text_by_call=selective_ocr)
    pdf_path = _make_pdf_with_pages(
        tmp_path,
        "partial_ocr.pdf",
        [("image", _make_png_bytes()), ("image", _make_png_bytes())],
    )

    res = pdf_parser.parse_pdf(pdf_path)
    assert res["page_count"] == 2
    assert res["ocr_failed_pages"] == [1]
    assert res["page_details"][0]["modality"] == "ocr_failed"
    assert res["page_details"][1]["modality"] == "ocr"
    assert "Recovered text from scanned page two" in res["pages"][1]


# 6. Mixed PDF containing text and scanned pages (both persisted & indexed accurately)
def test_mixed_pdf_text_and_scanned_pages_persist_and_index(tmp_path, monkeypatch, session_factory):
    _mock_tesseract_ok(monkeypatch, text_by_call=lambda _: "Scanned page two OCR content ready for embeddings.")
    pdf_path = _make_pdf_with_pages(
        tmp_path,
        "mixed.pdf",
        [
            ("text", "Selectable page one content with plenty of characters for chunking."),
            ("image", _make_png_bytes()),
        ],
    )
    parsed = pdf_parser.parse_pdf(pdf_path)
    assert parsed["ocr_failed_pages"] == []

    s = session_factory()
    try:
        sid = main_mod._persist_pdf(s, file_id=1, filename="mixed.pdf", parsed=parsed, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
    finally:
        s.close()

    c = _make_client(session_factory)
    r = c.post(f"/sources/{sid}/index", json={"chunk_strategy": "paragraph"})
    assert r.status_code == 202
    final = _poll_run(c, r.json()["id"])
    assert final["status"] == "completed"
    assert final["chunk_count"] == 2


# 7 & 8. Background indexing failure on OCR-failed source, retry, accurate status & chunk counts
def test_ocr_failed_source_never_completes_and_retry_succeeds(tmp_path, monkeypatch, session_factory):
    _mock_tesseract_missing(monkeypatch)
    pdf_path = _make_pdf_with_pages(tmp_path, "all_scanned.pdf", [("image", _make_png_bytes())])
    parsed = pdf_parser.parse_pdf(pdf_path)
    assert parsed["ocr_failed_pages"] == [1]

    s = session_factory()
    try:
        sid = main_mod._persist_pdf(s, file_id=1, filename="all_scanned.pdf", parsed=parsed, tenant_id=1)
        s.add(SourceVersion(tenant_id=1, source_id=sid, version_no=1))
        s.commit()
        doc = s.query(Document).filter(Document.source_id == sid).one()
        assert doc.modality == "ocr_failed"
        assert doc.status == "quarantined"
    finally:
        s.close()

    c = _make_client(session_factory)
    r1 = c.post(f"/sources/{sid}/index", json={})
    assert r1.status_code == 202
    f1 = _poll_run(c, r1.json()["id"])
    assert f1["status"] == "failed"
    assert f1["chunk_count"] == 0

    # Simulate fixing OCR and re-extracting active text, then retrying indexing
    s = session_factory()
    try:
        doc = s.query(Document).filter(Document.source_id == sid).one()
        doc.modality = "ocr"
        doc.status = "active"
        doc.content = "Recovered OCR content after Tesseract installation on Linux."
        s.commit()
    finally:
        s.close()

    r2 = c.post(f"/sources/{sid}/index", json={})
    assert r2.status_code == 202
    f2 = _poll_run(c, r2.json()["id"])
    assert f2["status"] == "completed"
    assert f2["chunk_count"] == 1


# 9. Empty extraction must fail (never silently mark completed with 0 chunks)
def test_empty_extraction_marks_run_failed_not_completed(session_factory):
    s = session_factory()
    try:
        src = Source(tenant_id=1, source_type="file", name="empty_text.txt")
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1))
        s.add(Document(
            tenant_id=1, source_id=src.id, modality="text", title="empty_text.txt",
            page_number=1, version_no=1, status="active", content="   \n  ",
        ))
        s.commit()
        sid = src.id
    finally:
        s.close()

    c = _make_client(session_factory)
    r = c.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    final = _poll_run(c, r.json()["id"])
    assert final["status"] == "failed"
    assert final["chunk_count"] == 0


# 10. Progress polling observes intermediate chunk_count while status == 'running' & logs never leak content
def test_progress_polling_updates_chunk_count_mid_run_and_logs_are_safe(session_factory, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="routers.indexing")

    secret_phrase = "CONFIDENTIAL_DOCUMENT_SECRET_XYZ_999"
    s = session_factory()
    try:
        src = Source(tenant_id=1, source_type="file", name="progress.txt")
        s.add(src)
        s.flush()
        s.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1))
        # 24 paragraphs -> 2 batches (16 + 8)
        content = "\n\n".join(f"{secret_phrase} paragraph {i} " * 4 for i in range(24))
        s.add(Document(
            tenant_id=1, source_id=src.id, modality="text", title="progress.txt",
            page_number=1, version_no=1, status="active", content=content,
        ))
        s.commit()
        sid = src.id
    finally:
        s.close()

    c = _make_client(session_factory)
    seen_intermediate = []

    class _SlowBatch2Embedder(FakeEmbedder):
        def __init__(self):
            super().__init__(384)
            self.calls = 0

        def embed_documents(self, texts):
            self.calls += 1
            if self.calls == 2:
                # Batch 1 (16 chunks) is already committed; poll endpoint must see chunk_count == 16 while running
                time.sleep(0.1)
            return super().embed_documents(texts)

    set_embedder(_SlowBatch2Embedder())
    r = c.post(f"/sources/{sid}/index", json={})
    assert r.status_code == 202
    run_id = r.json()["id"]

    for _ in range(200):
        poll = c.get(f"/index-runs/{run_id}").json()
        if poll["status"] == "running" and poll["chunk_count"] > 0:
            seen_intermediate.append(poll["chunk_count"])
        if poll["status"] in ("completed", "failed"):
            final = poll
            break
        time.sleep(0.02)

    assert final["status"] == "completed"
    assert final["chunk_count"] == 24
    assert any(cnt == 16 for cnt in seen_intermediate)
    assert secret_phrase not in caplog.text

