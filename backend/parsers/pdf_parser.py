"""
parsers/pdf_parser.py — Extracts text from a PDF using PyMuPDF (fitz), with
resilient per-page Tesseract OCR fallback for scanned/image-only pages.
"""

import logging
import fitz  # PyMuPDF
from PIL import Image

from parsers.image_parser import (
    TESSERACT_MISSING_MSG,
    TesseractUnavailableError,
    _tesseract_available,
    ocr_pil_image,
)

logger = logging.getLogger(__name__)

MIN_SELECTABLE_TEXT_CHARS = 20
PDF_OCR_DPI = 150


def parse_pdf(filepath: str) -> dict:
    """
    Open the PDF and extract text from every page.
    - Pages with selectable text use PyMuPDF directly (no OCR needed).
    - Scanned pages (embedded image + <20 chars selectable text) fall back to OCR.
    - An OCR failure on one page is recorded on that page without aborting other pages.
    """
    doc = fitz.open(filepath)
    pages = []
    page_details = []
    ocr_failed_pages = []
    ocr_warnings = []

    try:
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text() or ""
            has_images = bool(page.get_images(full=False))
            needs_ocr = has_images and len(text.strip()) < MIN_SELECTABLE_TEXT_CHARS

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

            if not _tesseract_available():
                ocr_failed_pages.append(page_num)
                ocr_warnings.append(f"Page {page_num}: {TESSERACT_MISSING_MSG}")
                pages.append(text)
                page_details.append({
                    "page": page_num,
                    "text": text,
                    "modality": "ocr_failed",
                    "confidence": None,
                    "error": TESSERACT_MISSING_MSG,
                })
                continue

            pix = None
            rgb_pix = None
            try:
                pix = page.get_pixmap(dpi=PDF_OCR_DPI)
                if pix.n != 3 or pix.alpha:
                    rgb_pix = fitz.Pixmap(fitz.csRGB, pix)
                    src_pix = rgb_pix
                else:
                    src_pix = pix
                img = Image.frombytes("RGB", [src_pix.width, src_pix.height], src_pix.samples)
                try:
                    ocr_res = ocr_pil_image(img)
                finally:
                    img.close()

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
                rgb_pix = None
                pix = None
    finally:
        doc.close()

    return {
        "page_count": len(pages),
        "full_text": "\n".join(pages),
        "pages": pages,
        "page_details": page_details,
        "ocr_failed_pages": ocr_failed_pages,
        "ocr_warnings": ocr_warnings,
    }
