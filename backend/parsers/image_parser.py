"""
parsers/image_parser.py — OCR an image with Tesseract via pytesseract.
Returns extracted text, average confidence, and a modality flag.
No external LLM or vision API is used.
"""

import logging
import os
import shutil
import pytesseract
from PIL import Image
from fastapi import HTTPException

logger = logging.getLogger(__name__)

# ── Tesseract path auto-detection ────────────────────────────────────────────
# On Linux/Render, tesseract must be on PATH (installed via apt-get tesseract-ocr).
# On Windows, fall back to the standard UB-Mannheim install path if not on PATH.
_WINDOWS_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.name == "nt" and not shutil.which("tesseract") and os.path.exists(_WINDOWS_DEFAULT):
    pytesseract.pytesseract.tesseract_cmd = _WINDOWS_DEFAULT

TESSERACT_MISSING_MSG = (
    "Tesseract OCR engine is not installed or not found on PATH. "
    "Install the 'tesseract-ocr' system package (Linux/Render) or Tesseract for Windows."
)


class TesseractUnavailableError(RuntimeError):
    """Raised when Tesseract OCR is required but the executable is not installed."""


def get_tesseract_status() -> dict:
    """Return availability, resolved path, and version of the Tesseract binary."""
    cmd = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract") or "tesseract"
    resolved = shutil.which(cmd) or (cmd if os.path.isabs(cmd) and os.path.exists(cmd) else None)
    try:
        version = str(pytesseract.get_tesseract_version())
        return {"available": True, "version": version, "path": resolved}
    except Exception:
        return {"available": False, "version": None, "path": resolved}


def _tesseract_available() -> bool:
    """Return True if the Tesseract binary can be found and executed."""
    return get_tesseract_status()["available"]


def ocr_pil_image(img: Image.Image) -> dict:
    """
    Run Tesseract OCR on an already-opened PIL Image.
    Shared by image_parser and pdf_parser (scanned PDF pages).
    """
    if not _tesseract_available():
        logger.warning("OCR skipped: Tesseract unavailable")
        raise TesseractUnavailableError(TESSERACT_MISSING_MSG)

    logger.info("OCR started (width=%s, height=%s)", getattr(img, "width", None), getattr(img, "height", None))
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

    confidences = [
        int(c) for c in data["conf"]
        if str(c).lstrip("-").isdigit() and int(c) != -1
    ]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    words = [w for w in data["text"] if w.strip()]
    full_text = " ".join(words)

    warnings = []
    if avg_confidence < 60 or len(full_text) < 20:
        modality = "ocr_low_confidence"
        warnings.append(
            f"Low OCR quality: avg confidence {avg_confidence:.1f}%, "
            f"extracted {len(full_text)} characters. "
            "Consider using a higher-resolution image."
        )
    else:
        modality = "ocr"

    logger.info(
        "OCR completed (modality=%s, chars=%d, avg_confidence=%.2f)",
        modality, len(full_text), round(avg_confidence, 2),
    )

    return {
        "text":       full_text,
        "modality":   modality,
        "confidence": round(avg_confidence, 2),
        "warnings":   warnings,
    }


def parse_image(filepath: str) -> dict:
    """
    Run Tesseract OCR on the image file.

    Raises:
        HTTPException 503 if Tesseract engine is not installed.
    """
    if not _tesseract_available():
        raise HTTPException(status_code=503, detail=TESSERACT_MISSING_MSG)

    with Image.open(filepath) as img:
        return ocr_pil_image(img)
