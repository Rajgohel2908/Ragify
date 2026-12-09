"""
parsers/image_parser.py — Provider-independent OCR interface.

Providers:
  - gemini:    Cloud OCR via Google Gemini API (google-genai) for scanned PDFs and images.
  - tesseract: Optional local Tesseract OCR fallback if installed.
  - none:      OCR disabled.

No local RapidOCR/ONNX OCR models are used or initialized.
"""

import gc
import io
import json
import logging
import os
import shutil
import threading
import time
from typing import Optional

import pytesseract
from PIL import Image
from fastapi import HTTPException
from pydantic import BaseModel

import config

logger = logging.getLogger(__name__)

# ── Tesseract optional fallback auto-detection ───────────────────────────────
_WINDOWS_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.name == "nt" and not shutil.which("tesseract") and os.path.exists(_WINDOWS_DEFAULT):
    pytesseract.pytesseract.tesseract_cmd = _WINDOWS_DEFAULT

OCR_MISSING_MSG = (
    "No OCR engine is available. Configure GEMINI_API_KEY for Gemini Cloud OCR "
    "or install Tesseract OCR."
)
TESSERACT_MISSING_MSG = OCR_MISSING_MSG  # backwards-compatible alias

MAX_OCR_IMAGE_DIM = 1280

_OCR_PROMPT = (
    "You are a verbatim OCR transcription engine. Transcribe ALL visible text from this page image "
    "faithfully and completely. Do NOT summarize, paraphrase, explain, or rewrite.\n"
    "Rules:\n"
    "1. Preserve headings, paragraphs, bullet lists, tables (as clean Markdown or aligned columns), "
    "numbers, dates, codes, and reading order.\n"
    "2. If a word or region is genuinely illegible, output [ILLEGIBLE] instead of guessing.\n"
    "3. If the page has no readable text, return an empty extracted_text string and ocr_status='empty'.\n"
    "4. Return JSON matching the schema with page_number, extracted_text, ocr_status ('ok'|'illegible'|'empty'), "
    "and confidence (0 to 100)."
)


class _GeminiOCRSchema(BaseModel):
    page_number: int
    extracted_text: str
    ocr_status: str
    confidence: float


class TesseractUnavailableError(RuntimeError):
    """Raised when OCR is required but no OCR provider is configured/available."""


class GeminiOCRError(RuntimeError):
    """Raised when Gemini Cloud OCR fails after retries or due to a non-retriable error."""


_genai_client = None
_genai_client_lock = threading.Lock()
_gemini_semaphore: Optional[threading.Semaphore] = None
_gemini_sem_lock = threading.Lock()

_metrics_lock = threading.Lock()
_ocr_metrics = {
    "pages_processed": 0,
    "api_errors": 0,
    "estimated_input_tokens": 0,
    "estimated_output_tokens": 0,
}


def get_ocr_metrics() -> dict:
    with _metrics_lock:
        return dict(_ocr_metrics)


def _record_metrics(*, pages: int = 0, errors: int = 0, in_tok: int = 0, out_tok: int = 0) -> None:
    with _metrics_lock:
        _ocr_metrics["pages_processed"] += pages
        _ocr_metrics["api_errors"] += errors
        _ocr_metrics["estimated_input_tokens"] += in_tok
        _ocr_metrics["estimated_output_tokens"] += out_tok


def _get_gemini_semaphore() -> threading.Semaphore:
    global _gemini_semaphore
    if _gemini_semaphore is None:
        with _gemini_sem_lock:
            if _gemini_semaphore is None:
                limit = max(1, int(getattr(config, "GEMINI_OCR_MAX_CONCURRENCY", 1)))
                _gemini_semaphore = threading.Semaphore(limit)
    return _gemini_semaphore


def _has_gemini_key() -> bool:
    key = (getattr(config, "GEMINI_API_KEY", "") or "").strip()
    return bool(key) and key != "your_gemini_api_key_here"


def _get_genai_client():
    global _genai_client
    if _genai_client is None:
        with _genai_client_lock:
            if _genai_client is None:
                from google import genai
                timeout_s = max(5, int(getattr(config, "GEMINI_OCR_TIMEOUT", 30)))
                _genai_client = genai.Client(
                    api_key=config.GEMINI_API_KEY,
                    http_options={"timeout": timeout_s * 1000},
                )
    return _genai_client


def get_tesseract_status() -> dict:
    """Return availability, resolved path, and version of the optional Tesseract binary."""
    cmd = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract") or "tesseract"
    resolved = shutil.which(cmd) or (cmd if os.path.isabs(cmd) and os.path.exists(cmd) else None)
    try:
        version = str(pytesseract.get_tesseract_version())
        return {"available": True, "version": version, "path": resolved}
    except Exception:
        return {"available": False, "version": None, "path": resolved}


def _resolve_ocr_provider() -> Optional[str]:
    """Select active OCR provider: 'gemini' | 'tesseract' | None."""
    pref = (getattr(config, "OCR_PROVIDER", "auto") or "auto").strip().lower()
    if pref == "none":
        return None
    if pref == "gemini":
        return "gemini" if _has_gemini_key() else None
    if pref == "tesseract":
        return "tesseract" if get_tesseract_status()["available"] else None
    # auto: prefer Gemini Cloud OCR when GEMINI_API_KEY is configured, else Tesseract fallback
    if _has_gemini_key():
        return "gemini"
    if get_tesseract_status()["available"]:
        return "tesseract"
    return None


def get_ocr_status() -> dict:
    """Return overall OCR availability and active provider."""
    tess = get_tesseract_status()
    gemini_ready = _has_gemini_key()
    provider = _resolve_ocr_provider()
    return {
        "available": provider is not None,
        "provider": provider,
        "gemini": gemini_ready,
        "gemini_model": getattr(config, "GEMINI_OCR_MODEL", "gemini-3.5-flash-lite") if gemini_ready else None,
        "tesseract": tess,
    }


def _tesseract_available() -> bool:
    """Backwards-compatible check: True if any configured OCR provider is available."""
    return get_ocr_status()["available"]


def _sanitize_api_error(exc: Exception) -> str:
    """Return a content-free, credential-free error summary."""
    msg = str(exc).lower()
    if "429" in msg or "quota" in msg or "resource_exhausted" in msg or "rate" in msg:
        return "Gemini OCR rate limit or quota exceeded."
    if "timeout" in msg or "timed out" in msg or "504" in msg:
        return "Gemini OCR request timed out."
    if "401" in msg or "403" in msg or "api key" in msg or "permission" in msg:
        return "Gemini OCR authentication failed."
    if "400" in msg or "invalid" in msg:
        return "Gemini OCR rejected invalid request."
    return f"Gemini OCR request failed ({type(exc).__name__})."


def _is_retriable_gemini_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    # Never retry permanent client/auth/invalid-request errors
    if any(x in msg for x in ("400", "401", "403", "404", "api key not valid", "invalid argument", "permission_denied")):
        return False
    # Retry transient 429/rate-limit, 5xx, network, and timeout errors
    return any(
        x in msg
        for x in ("429", "rate", "resource_exhausted", "quota", "500", "502", "503", "504", "unavailable", "timeout", "timed out", "connect", "connection")
    )


def _encode_image_for_gemini(img: Image.Image) -> bytes:
    """Downscale image to <= MAX_OCR_IMAGE_DIM and encode as compact JPEG bytes."""
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    if max(rgb.width, rgb.height) > MAX_OCR_IMAGE_DIM:
        resized = rgb.copy()
        resized.thumbnail((MAX_OCR_IMAGE_DIM, MAX_OCR_IMAGE_DIM), Image.Resampling.BILINEAR)
        if rgb is not img:
            rgb.close()
        rgb = resized
    buf = io.BytesIO()
    try:
        rgb.save(buf, format="JPEG", quality=85, optimize=True)
        return buf.getvalue()
    finally:
        buf.close()
        if rgb is not img:
            rgb.close()


def _run_gemini_ocr(img: Image.Image, page_number: int = 1) -> tuple[str, float, str, int]:
    """Run Gemini multimodal OCR on a single PIL image with retries and concurrency guard."""
    if not _has_gemini_key():
        raise TesseractUnavailableError(OCR_MISSING_MSG)

    from google.genai import types

    client = _get_genai_client()
    model_name = getattr(config, "GEMINI_OCR_MODEL", "gemini-3.5-flash-lite")
    max_retries = max(0, int(getattr(config, "GEMINI_OCR_MAX_RETRIES", 3)))
    img_bytes = _encode_image_for_gemini(img)
    sem = _get_gemini_semaphore()

    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            with sem:
                response = client.models.generate_content(
                    model=model_name,
                    contents=[
                        f"Page number: {page_number}\n{_OCR_PROMPT}",
                        types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_schema=_GeminiOCRSchema,
                    ),
                )
            raw_text = (getattr(response, "text", None) or "").strip()
            usage = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0) if usage else max(258, len(img_bytes) // 100)
            out_tok = int(getattr(usage, "candidates_token_count", 0) or 0) if usage else max(1, len(raw_text) // 4)

            extracted_text = ""
            ocr_status = "ok"
            confidence = 90.0

            if raw_text:
                try:
                    parsed = json.loads(raw_text)
                    extracted_text = str(parsed.get("extracted_text", "") or "").strip()
                    ocr_status = str(parsed.get("ocr_status", "ok") or "ok").strip().lower()
                    confidence = float(parsed.get("confidence", 90.0) or 0.0)
                except (ValueError, TypeError):
                    extracted_text = raw_text
                    confidence = 80.0

            if not extracted_text:
                ocr_status = "empty"
                confidence = 0.0

            _record_metrics(pages=1, in_tok=in_tok, out_tok=out_tok)
            return extracted_text, max(0.0, min(100.0, confidence)), ocr_status, in_tok + out_tok

        except Exception as exc:
            last_exc = exc
            _record_metrics(errors=1)
            retriable = _is_retriable_gemini_error(exc)
            sanitized = _sanitize_api_error(exc)
            if attempt < max_retries and retriable:
                backoff = min(8.0, 1.0 * (2 ** attempt))
                logger.warning(
                    "Gemini OCR transient error (page=%s, attempt=%d/%d): %s Retrying in %.1fs",
                    page_number, attempt + 1, max_retries + 1, sanitized, backoff,
                )
                time.sleep(backoff)
                continue
            logger.error("Gemini OCR failed (page=%s): %s", page_number, sanitized)
            raise GeminiOCRError(sanitized) from None

    raise GeminiOCRError(_sanitize_api_error(last_exc) if last_exc else "Gemini OCR failed.")


def _run_tesseract(img: Image.Image) -> tuple[str, float, str, int]:
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    confidences = [
        int(c) for c in data["conf"]
        if str(c).lstrip("-").isdigit() and int(c) != -1
    ]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
    words = [w for w in data["text"] if w.strip()]
    text = " ".join(words)
    status = "ok" if text else "empty"
    _record_metrics(pages=1)
    return text, avg_confidence, status, 0


def ocr_pil_image(img: Image.Image, page_number: int = 1) -> dict:
    """
    Run OCR on an already-opened PIL Image using the active OCR provider.
    Shared by image_parser and pdf_parser (scanned PDF pages).
    """
    provider = _resolve_ocr_provider()
    if provider is None:
        logger.warning("OCR skipped: no OCR engine available")
        raise TesseractUnavailableError(OCR_MISSING_MSG)

    logger.info(
        "OCR started (provider=%s, page=%s, width=%s, height=%s)",
        provider, page_number, getattr(img, "width", None), getattr(img, "height", None),
    )

    if provider == "gemini":
        full_text, avg_confidence, ocr_status, est_tokens = _run_gemini_ocr(img, page_number=page_number)
    else:
        full_text, avg_confidence, ocr_status, est_tokens = _run_tesseract(img)

    warnings = []
    if ocr_status == "illegible" or avg_confidence < 60 or len(full_text) < 20:
        modality = "ocr_low_confidence"
        warnings.append(
            f"Low OCR quality: status={ocr_status}, confidence={avg_confidence:.1f}%, "
            f"extracted {len(full_text)} characters."
        )
    else:
        modality = "ocr"

    logger.info(
        "OCR completed (provider=%s, page=%s, modality=%s, status=%s, chars=%d, confidence=%.2f, est_tokens=%d)",
        provider, page_number, modality, ocr_status, len(full_text), round(avg_confidence, 2), est_tokens,
    )

    return {
        "page_number":      page_number,
        "text":             full_text,
        "modality":         modality,
        "confidence":       round(avg_confidence, 2),
        "status":           ocr_status,
        "warnings":         warnings,
        "provider":         provider,
        "estimated_tokens": est_tokens,
    }


def parse_image(filepath: str) -> dict:
    """
    Validate and run OCR on the image file.

    Raises:
        HTTPException 503 if no OCR engine is available (for valid images).
    """
    # Validate image format/integrity before checking OCR availability so
    # spoofed or corrupt uploads still fail with 400 rather than 503.
    with Image.open(filepath) as img:
        img.load()
        if not _tesseract_available():
            raise HTTPException(status_code=503, detail=OCR_MISSING_MSG)
        res = ocr_pil_image(img, page_number=1)
    gc.collect()
    return res
