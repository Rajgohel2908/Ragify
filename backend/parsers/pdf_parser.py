"""
parsers/pdf_parser.py — Extracts text from a PDF using PyMuPDF (fitz), with
resilient per-page cloud/local OCR fallback for scanned/image-only pages.
"""

from typing import Optional
import gc
import hashlib
import logging
import fitz  # PyMuPDF
from PIL import Image

from parsers.image_parser import (
    GeminiOCRError,
    OCR_MISSING_MSG,
    TesseractUnavailableError,
    _tesseract_available,
    ocr_pil_image,
)

logger = logging.getLogger(__name__)

MIN_SELECTABLE_TEXT_CHARS = 20
PDF_OCR_DPI = 120
PDF_MAX_OCR_DIM = 1280


def ocr_pdf_page(fitz_doc, page_num: int, seen_page_ocr: Optional[dict] = None) -> dict:
    """
    Render and OCR a single 1-based page from an already-open PyMuPDF document.
    Releases MuPDF pixmap and shrinks internal store immediately.
    """
    page = fitz_doc[page_num - 1]
    pix = None
    try:
        rect = page.rect
        max_pt = max(float(rect.width), float(rect.height), 1.0)
        scale = min(PDF_OCR_DPI / 72.0, float(PDF_MAX_OCR_DIM) / max_pt)
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
        page_hash = hashlib.sha256(pix.samples).hexdigest()

        if seen_page_ocr is not None and page_hash in seen_page_ocr:
            pix = None
            return seen_page_ocr[page_hash]

        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        pix = None
        try:
            ocr_res = ocr_pil_image(img, page_number=page_num)
            if seen_page_ocr is not None:
                seen_page_ocr[page_hash] = ocr_res
            return ocr_res
        finally:
            img.close()
    finally:
        pix = None
        fitz.TOOLS.store_shrink(100)


def _page_has_visual_content(page) -> bool:
    """Return True when a PDF page contains raster images, Form XObjects, or vector drawings."""
    if page.get_images(full=False):
        return True
    if hasattr(page, "get_xobjects") and page.get_xobjects():
        return True
    if hasattr(page, "get_drawings") and page.get_drawings():
        return True
    return False


def parse_pdf(filepath: str, defer_ocr: bool = False) -> dict:
    """
    Open the PDF and extract text from every page.
    - Pages with selectable text use PyMuPDF directly (no OCR API calls).
    - Scanned or vector-outlined pages (visual content + <20 chars selectable text) either:
        * when defer_ocr=True: are marked modality='ocr_pending' for async worker OCR, or
        * when defer_ocr=False: fall back to OCR immediately.
    - Identical rendered pages within the same PDF reuse cached OCR output (no duplicate calls).
    - An OCR failure on one page is recorded on that page without aborting other pages.
    """
    doc = fitz.open(filepath)
    pages = []
    page_details = []
    ocr_failed_pages = []
    ocr_pending_pages = []
    ocr_warnings = []
    seen_page_ocr: dict = {}

    try:
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text() or ""
            has_visual = _page_has_visual_content(page)
            needs_ocr = has_visual and len(text.strip()) < MIN_SELECTABLE_TEXT_CHARS

            if not needs_ocr:
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "text",
                    "confidence": None,
                    "error": None,
                })
                continue

            if defer_ocr:
                ocr_pending_pages.append(page_num)
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_pending",
                    "confidence": None,
                    "error": None,
                })
                continue

            if not _tesseract_available():
                ocr_failed_pages.append(page_num)
                ocr_warnings.append(f"Page {page_num}: {OCR_MISSING_MSG}")
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_failed",
                    "confidence": None,
                    "error": OCR_MISSING_MSG,
                })
                continue

            try:
                ocr_res = ocr_pdf_page(doc, page_num, seen_page_ocr=seen_page_ocr)

                ocr_text = ocr_res.get("text", "") or ""
                combined = f"{text.strip()}\n{ocr_text}".strip() if text.strip() and ocr_text else (ocr_text or text)
                pages.append(combined)
                ocr_warnings.extend(ocr_res.get("warnings", []))
                page_details.append({
                    "page": page_num,
                    "text": combined,
                    "modality": ocr_res.get("modality", "ocr"),
                    "confidence": ocr_res.get("confidence"),
                    "error": None,
                })
            except TesseractUnavailableError as exc:
                ocr_failed_pages.append(page_num)
                ocr_warnings.append(f"Page {page_num}: {exc}")
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_failed",
                    "confidence": None,
                    "error": str(exc),
                })
            except GeminiOCRError as exc:
                err_msg = f"Page {page_num}: {exc}"
                ocr_failed_pages.append(page_num)
                ocr_warnings.append(err_msg)
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_failed",
                    "confidence": None,
                    "error": str(exc),
                })
            except Exception as exc:
                err_msg = f"OCR failed on page {page_num} ({type(exc).__name__})."
                logger.warning("PDF page OCR error on page %s: %s", page_num, type(exc).__name__)
                ocr_failed_pages.append(page_num)
                ocr_warnings.append(err_msg)
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_failed",
                    "confidence": None,
                    "error": err_msg,
                })
            finally:
                if page_num % 10 == 0:
                    gc.collect()
    finally:
        doc.close()

    return {
        "page_count": len(pages),
        "full_text": "\n".join(pages),
        "pages": pages,
        "page_details": page_details,
        "ocr_failed_pages": ocr_failed_pages,
        "ocr_pending_pages": ocr_pending_pages,
        "ocr_warnings": ocr_warnings,
    }
