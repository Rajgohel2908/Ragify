"""
main.py — FastAPI entry point for Ragify (Phase 1 + Phase 2 + Phase 3).

Phase 1 endpoints (unchanged):
  POST /upload              — Upload a file, profile it, save to DB
  GET  /reports/{file_id}  — Retrieve one saved report
  GET  /reports             — List all uploads with a short summary

Phase 2 endpoints (unchanged):
  POST /ingest/url                    — Web ingestion via sitemap/URL
  GET  /sources                       — List all sources with counts
  GET  /sources/{id}/documents        — List documents for a source
  GET  /sources/{id}/quality          — Aggregate quality report
  GET  /documents/{id}               — Full document with content

Phase 3 endpoints (new):
  POST /sources/{id}/roles/infer              — Infer column roles
  GET  /sources/{id}/roles                    — Get column roles
  PUT  /sources/{id}/roles                    — Update column roles (confirmed)
  POST /sources/{id}/proposals/generate       — Generate cleaning proposals
  GET  /sources/{id}/proposals                — List proposals
  POST /proposals/{id}/approve                — Approve a proposal
  POST /proposals/{id}/reject                 — Reject a proposal
  POST /sources/{id}/proposals/approve-all    — Bulk approve
  POST /sources/{id}/apply                    — Apply approved proposals
  GET  /sources/{id}/versions                 — List versions
  GET  /sources/{id}/versions/{n}/profile     — Version profile
  GET  /sources/{id}/diff                     — Diff two versions
  GET  /sources/{id}/rows                     — Paginated rows
"""

import gc
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
import uuid
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, UploadFile, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

import config

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stderr,
    )

logger = logging.getLogger(__name__)

# ── Local imports ─────────────────────────────────────────────────────────────
from db import (
    init_db, get_db, set_tenant_context,
    FileRecord, QualityReport,
    Source, Document, Record,
    SourceVersion,
    safe_json,
)
from auth.dependencies import AuthContext, get_current_auth, require_role, require_tenant

from parsers.csv_parser   import parse_csv, parse_xlsx
from parsers.pdf_parser   import parse_pdf
from parsers.docx_parser  import parse_docx
from parsers.image_parser import parse_image
from parsers.txt_parser   import parse_txt, strip_nul, strip_nul_deep

from profiler.structured_profiler   import profile_structured
from profiler.unstructured_profiler import profile_unstructured
from profiler.text_quality import compute_content_hash, run_all_checks
from storage import (
    build_object_key,
    delete_from_supabase,
    is_supabase_storage_configured,
    upload_file_to_supabase,
    upload_to_supabase,
)

# Phase 2 routers
from routers.ingest    import router as ingest_router
from routers.sources   import router as sources_router
from routers.documents import router as documents_router

# Phase 3 router
from routers.cleaning  import router as cleaning_router

# Phase 4 routers
from routers.indexing  import router as indexing_router
from routers.rag       import router as rag_router

# Phase 6B router
from routers.recommender import router as recommender_router

# Phase 7 routers
from routers.eval import router as eval_router
from routers.doctor import router as doctor_router

# Stage 1: Auth router
from routers.auth import router as auth_router, canonical_router as canonical_auth_router
from routers.tenants import router as tenants_router

# Stage 3: Spaces, Assistants, API Keys & Public Chat routers
from routers.public_chat import router as public_chat_router
from routers.workspace_chat import router as workspace_chat_router
from routers.insights import router as insights_router
from routers.spaces import router as spaces_router
from routers.assistants import router as assistants_router
from routers.api_keys import router as api_keys_router
from routers.connectors import router as connectors_router
from routers.access import router as access_router
from routers.admin import router as admin_router

# ── Constants ─────────────────────────────────────────────────────────────────
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
UPLOAD_STREAM_CHUNK_BYTES = 1024 * 1024  # 1 MB
CLIENT_CHUNK_SIZE_BYTES = 2 * 1024 * 1024  # 2 MB
SUPABASE_STREAM_THRESHOLD_BYTES = 1024 * 1024  # 1 MB
_UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")

ALLOWED_EXTENSIONS = {
    ".csv":  "csv",
    ".xlsx": "xlsx",
    ".pdf":  "pdf",
    ".docx": "docx",
    ".txt":  "txt",
    ".png":  "image",
    ".jpg":  "image",
    ".jpeg": "image",
    ".tiff": "image",
    ".bmp":  "image",
    ".webp": "image",
}

UPLOAD_DIR: Path = (Path(os.environ["UPLOAD_DIR"]).resolve() if os.environ.get("UPLOAD_DIR") else Path(__file__).resolve().parent / "uploads")

# Support hiding /docs, /redoc, /openapi.json in production (default: disabled)
ENABLE_DOCS = os.getenv("ENABLE_DOCS", "0").strip().lower() in ("1", "true", "yes")

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    startup()
    yield


# ── App init ──────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Ragify — Train, Embed, Retrieve",
    description="Ragify — Place where knowledge lives. Train, embed, retrieve your files into RAG.",
    version="4.0.0",
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
    lifespan=_lifespan,
)

# CORS: never pair allow_credentials=True with allow_origins=["*"]
if config.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Register routers
app.include_router(auth_router)                # Stage 1 Auth (/api/v1/auth)
app.include_router(canonical_auth_router)       # Stage 1 Auth canonical (/auth)
app.include_router(tenants_router)              # Tenant members, invites, lifecycle (/tenants)
app.include_router(public_chat_router) # Stage 3 Public Chat & Hosted
app.include_router(workspace_chat_router) # Persistent Workspace Chat & History
app.include_router(insights_router)    # Workspace Query Insights & Knowledge Gaps
app.include_router(spaces_router)      # Stage 3 Spaces
app.include_router(assistants_router)  # Stage 3 Assistants
app.include_router(api_keys_router)    # Stage 3 API Keys
app.include_router(connectors_router)  # Stage A Connectors & Vault (/connectors)
app.include_router(connectors_router, prefix="/v1")  # Stage A Connectors & Vault (/v1/connectors)
app.include_router(access_router)      # Stages C & D Access & Semantic Layer
app.include_router(ingest_router)
app.include_router(sources_router)
app.include_router(documents_router)
app.include_router(cleaning_router)   # Phase 3
app.include_router(indexing_router)   # Phase 4
app.include_router(rag_router)        # Phase 4
app.include_router(recommender_router) # Phase 6B
app.include_router(eval_router)        # Phase 7 Stage 1
app.include_router(doctor_router)      # Phase 7 Stage 2
app.include_router(admin_router)       # Platform Admin (/admin/*)


# ── Security Headers Middleware ───────────────────────────────────────────────
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """
    Apply standard security hardening headers to all responses:
    - HSTS (when served over HTTPS or cookie secure mode enabled)
    - X-Frame-Options: DENY (anti-clickjacking)
    - X-Content-Type-Options: nosniff (anti-MIME-confusion)
    - Referrer-Policy: strict-origin-when-cross-origin
    - Permissions-Policy: disable unused browser sensors
    - Content-Security-Policy (CSP)
    """
    response = await call_next(request)

    if request.url.scheme == "https" or config.RAGIFY_COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' data: https:; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "font-src 'self' https: data:; "
        "connect-src 'self' http: https:;"
    )
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch unhandled exceptions and return a consistent, non-leaking JSON 500."""
    req_id = uuid.uuid4().hex[:12]
    logger.exception("Unhandled exception [request_id=%s] %s %s", req_id, request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": req_id},
    )


@app.get("/health", include_in_schema=False)
def health():
    """Lightweight health check for Render / load balancers (no DB or ML queries)."""
    return {"status": "ok", "app": "Ragify", "version": "4.0.0"}


@app.get("/readyz", include_in_schema=False)
def readyz():
    """Readiness probe: checks DB connectivity and production secret configuration."""
    from fastapi.responses import JSONResponse
    from sqlalchemy import text as _sqla_text
    from db import engine

    checks = {"db": False, "secrets": True}
    try:
        with engine.connect() as conn:
            conn.execute(_sqla_text("SELECT 1"))
        checks["db"] = True
    except Exception:
        checks["db"] = False

    if config.IS_PRODUCTION:
        try:
            if config.RAGIFY_MFA_ENCRYPTION_KEY in ("ragify_mfa_key_change_in_prod_32b!", "locus_mfa_key_change_in_prod_32b!", ""):
                checks["secrets"] = False
            else:
                from vault.keys import get_master_keyring
                get_master_keyring()
        except Exception:
            checks["secrets"] = False

    ready = all(checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", "checks": checks},
    )


@app.get("/", include_in_schema=False)
def root():
    """Root health and heartbeat endpoint."""
    if ENABLE_DOCS:
        return RedirectResponse(url="/docs")
    return {"status": "online", "app": "Ragify Platform", "version": "4.0.0"}



def startup():
    """Verify environment, create uploads folder and initialise DB tables on first run."""
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError(
            "DATABASE_URL environment variable is required but not set. "
            "Please configure DATABASE_URL in your environment or backend/.env file."
        )
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if getattr(config, "LLM_PROVIDER", "gemini") == "gemini" and not gemini_key:
        logger.warning(
            "[WARN] LLM_PROVIDER=gemini but GEMINI_API_KEY is not configured or empty. "
            "Queries requiring LLM generation will return status 'llm_error'."
        )
        print(
            "[WARN] LLM_PROVIDER=gemini but GEMINI_API_KEY is not configured or empty. "
            "Queries requiring LLM generation will return status 'llm_error'."
        )
    if config.IS_PRODUCTION:
        if config.RAGIFY_MFA_ENCRYPTION_KEY in ("ragify_mfa_key_change_in_prod_32b!", "locus_mfa_key_change_in_prod_32b!", ""):
            raise RuntimeError("RAGIFY_MFA_ENCRYPTION_KEY must be set to a strong secret in production.")
        from vault.keys import get_master_keyring
        get_master_keyring()
        if os.getenv("ALLOW_SUPERUSER_DB", "0").strip().lower() not in ("1", "true", "yes"):
            from db import engine
            if engine.dialect.name == "postgresql":
                from sqlalchemy import text as _sqla_text
                with engine.connect() as _conn:
                    role_row = _conn.execute(_sqla_text(
                        "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
                    )).fetchone()
                    if role_row and (role_row[0] or role_row[1]):
                        raise RuntimeError(
                            "Production DB role has SUPERUSER or BYPASSRLS, which voids PostgreSQL RLS. "
                            "Use a non-privileged role (e.g. locus_app) or set ALLOW_SUPERUSER_DB=1 explicitly."
                        )

    UPLOAD_DIR.mkdir(exist_ok=True)
    skip_init = os.getenv("SKIP_INIT_DB", "0").strip().lower() in ("1", "true", "yes")
    if not skip_init:
        try:
            from db import engine
            from sqlalchemy import inspect as _sqla_inspect, text as _sqla_text
            if _sqla_inspect(engine).has_table("tenants"):
                if config.IS_PRODUCTION:
                    skip_init = True
                elif engine.dialect.name == "postgresql":
                    with engine.connect() as _conn:
                        is_super = _conn.execute(_sqla_text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")).scalar()
                        if not is_super:
                            skip_init = True
        except Exception:
            pass
    if not skip_init:
        init_db()
        # Phase 3: ensure version 1 exists for any source without one
        _backfill_source_versions()

    try:
        from db import SessionLocal
        from generation.llm import load_platform_llm_settings
        _s = SessionLocal()
        try:
            load_platform_llm_settings(_s)
        finally:
            _s.close()
    except Exception:
        pass

    # Phase 6A / 6A.3: Model Warm-up (disabled by default in production / Render 512MB tier)
    warmup = config.WARMUP_MODELS
    if warmup:
        import time
        try:
            from huggingface_hub import try_to_load_from_cache
        except ImportError:
            try_to_load_from_cache = lambda *a, **kw: True

        logger.info("[WARMUP] Starting model warm-up...")

        # ── 1. Embedder Breakdown ─────────────────────────────────────────────
        t0 = time.perf_counter()
        from indexing.embedder import get_embedder
        t_import_embed = time.perf_counter() - t0

        embed_model_name = config.EMBED_MODEL
        t0 = time.perf_counter()
        cached_embed = try_to_load_from_cache(embed_model_name, "config.json")
        t_resolve_embed = time.perf_counter() - t0
        if not cached_embed:
            print(f"[WARMUP] Embedder '{embed_model_name}' not cached; downloading from Hugging Face Hub once...")

        t0 = time.perf_counter()
        embedder = get_embedder()
        embedder._ensure_loaded()
        t_load_embed = time.perf_counter() - t0

        t0 = time.perf_counter()
        embedder.embed_query("warmup probe")
        t_infer_embed = time.perf_counter() - t0

        msg_embed = (
            f"[WARMUP] Embedder ({embed_model_name}): "
            f"import={t_import_embed:.3f}s | "
            f"resolve/network={t_resolve_embed:.3f}s | "
            f"weight_load={t_load_embed:.3f}s | "
            f"first_inference={t_infer_embed:.3f}s"
        )
        logger.info(msg_embed)
        print(msg_embed)

        # ── 2. Cross-Encoder Breakdown ────────────────────────────────────────
        t0 = time.perf_counter()
        from retrieval.rerank import get_reranker
        t_import_rerank = time.perf_counter() - t0

        rerank_model_name = config.RERANK_MODEL
        t0 = time.perf_counter()
        cached_rerank = try_to_load_from_cache(rerank_model_name, "config.json")
        t_resolve_rerank = time.perf_counter() - t0
        if not cached_rerank:
            print(f"[WARMUP] Cross-encoder '{rerank_model_name}' not cached; downloading from Hugging Face Hub once...")

        t0 = time.perf_counter()
        reranker = get_reranker()
        if hasattr(reranker, "_get_model"):
            reranker._get_model()
        t_load_rerank = time.perf_counter() - t0

        t0 = time.perf_counter()
        reranker.rerank("warmup query", [{"chunk_id": -1, "content": "warmup candidate chunk content", "score": 0.5}])
        t_infer_rerank = time.perf_counter() - t0

        msg_rerank = (
            f"[WARMUP] Cross-encoder ({rerank_model_name}): "
            f"import={t_import_rerank:.3f}s | "
            f"resolve/network={t_resolve_rerank:.3f}s | "
            f"weight_load={t_load_rerank:.3f}s | "
            f"first_inference={t_infer_rerank:.3f}s"
        )
        logger.info(msg_rerank)
        print(msg_rerank)

    from parsers.image_parser import get_ocr_status
    ocr_st = get_ocr_status()
    if ocr_st["available"]:
        logger.info("[OK] OCR ready (provider=%s)", ocr_st["provider"])
        print(f"[OK] OCR ready (provider={ocr_st['provider']}).")
    else:
        logger.warning("[WARN] No OCR engine available; image and scanned-PDF OCR unavailable.")
        print("[WARN] No OCR engine available; image and scanned-PDF OCR unavailable.")

    print("[OK] Ragify ready. DB tables ready. Uploads dir ready.")
    try:
        import socket as _socket
        _port = os.getenv("PORT", "8000")
        with _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM) as _s:
            _s.connect(("8.8.8.8", 80))
            _lan_ip = _s.getsockname()[0]
        print(f"     Local:   http://127.0.0.1:{_port}")
        print(f"     Network: http://{_lan_ip}:{_port}")
    except Exception:
        pass


def _backfill_source_versions():
    """
    Ensure every source has a source_versions row for version 1.
    This is also handled by the SQL migration, but we run it in Python
    too so that tests using SQLite don't need the SQL backfill.
    """
    from db import Source, SourceVersion, SessionLocal
    db = SessionLocal()
    try:
        sources = db.query(Source).all()
        for s in sources:
            exists = (
                db.query(SourceVersion)
                .filter(
                    SourceVersion.source_id == s.id,
                    SourceVersion.version_no == 1,
                )
                .first()
            )
            if not exists:
                sv = SourceVersion(
                    tenant_id      = s.tenant_id,
                    source_id      = s.id,
                    version_no     = 1,
                    parent_version = None,
                    note           = "initial version (backfill)",
                )
                db.add(sv)
        db.commit()
    finally:
        db.close()


# ── Helpers ───────────────────────────────────────────────────────────────────

def sanitize_filename(filename: str) -> str:
    """
    Sanitize client-supplied filename:
      - Unquote URL encodings (e.g. %00)
      - Extract basename (supporting both / and \\ separators)
      - Strip control characters (including null bytes)
      - Preserve clean unicode characters
      - Bound maximum length to 255 chars preserving extension
      - Fallback to safe default if empty
    """
    if not filename:
        return "unnamed"

    try:
        decoded = urllib.parse.unquote(filename)
    except Exception:
        decoded = filename

    clean = os.path.basename(decoded.replace("\\", "/"))
    clean = re.sub(r"[\x00-\x1f\x7f]", "", clean)
    clean = clean.strip()
    if not clean or clean in (".", ".."):
        clean = "unnamed"

    if len(clean) > 255:
        p = Path(clean)
        ext = p.suffix[:20]
        stem = p.stem[:255 - len(ext)]
        clean = f"{stem}{ext}"

    return clean


def detect_format(filename: str) -> str:
    """Return canonical format string based on file extension."""
    ext = Path(filename).suffix.lower()
    fmt = ALLOWED_EXTENSIONS.get(ext)
    if fmt is None:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{ext}'. "
                   f"Allowed: {', '.join(ALLOWED_EXTENSIONS.keys())}",
        )
    return fmt


# ── Phase 2 persistence helpers ───────────────────────────────────────────────

def _persist_structured(db: Session, file_id: int, filename: str, df, *, tenant_id: int) -> int:
    """
    Persist CSV/XLSX data:
      - One sources row (source_type='file')
      - One records row per DataFrame row (NaN → None)

    Returns the new source_id.
    """
    source = Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id)
    db.add(source)
    db.flush()

    # Phase 3: create version 1 for this source
    db.add(SourceVersion(
        tenant_id=tenant_id,
        source_id=source.id, version_no=1,
        parent_version=None, note="initial version",
    ))

    for idx, row in df.iterrows():
        # Convert row to dict; replace NaN/NA with None for clean JSON
        row_dict = {}
        for col, val in row.items():
            import math
            try:
                if val is None or (isinstance(val, float) and math.isnan(val)):
                    row_dict[col] = None
                else:
                    row_dict[col] = val
            except (TypeError, ValueError):
                row_dict[col] = str(val)

        record = Record(
            tenant_id=tenant_id,
            source_id=source.id,
            row_index=int(idx),
            data=safe_json(row_dict),
            version_no=1,
            status="active",
        )
        db.add(record)

    return source.id


def _persist_pdf(db: Session, file_id: int, filename: str, parsed: dict, *, tenant_id: int) -> int:
    """
    Persist PDF content:
      - One sources row
      - One documents row per page (preserving extractable pages even if another page failed OCR)

    Returns source_id.
    """
    source = Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id)
    db.add(source)
    db.flush()

    page_details = parsed.get("page_details")
    storage_key = parsed.get("_storage_key")
    local_path = parsed.get("_local_path")
    if page_details:
        for detail in page_details:
            page_num = detail.get("page", 1)
            text = strip_nul(detail.get("text") or "")
            modality = detail.get("modality") or "text"
            confidence = detail.get("confidence")
            ocr_err = detail.get("error")
            quality = run_all_checks(text)
            is_ocr_failed = modality == "ocr_failed"
            is_ocr_pending = modality == "ocr_pending"
            if is_ocr_failed:
                meta = {"ocr_failed": True, "quarantine_reason": ocr_err}
            elif is_ocr_pending:
                meta = {
                    "ocr_pending": True,
                    "storage_key": storage_key,
                    "local_path": local_path,
                }
            else:
                meta = {}
            doc = Document(
                tenant_id=tenant_id,
                source_id=source.id,
                modality=modality,
                title=f"{filename} — Page {page_num}",
                page_number=page_num,
                content=text,
                content_hash=compute_content_hash(text),
                word_count=len(text.split()),
                extraction_confidence=confidence,
                status="quarantined" if is_ocr_failed else "active",
                quality=safe_json(quality),
                metadata_=safe_json(meta),
            )
            db.add(doc)
        return source.id

    for page_num, page_text in enumerate(parsed.get("pages", []), start=1):
        text = strip_nul(page_text or "")
        quality = run_all_checks(text)
        doc = Document(
            tenant_id=tenant_id,
            source_id=source.id,
            modality="text",
            title=f"{filename} — Page {page_num}",
            page_number=page_num,
            content=text,
            content_hash=compute_content_hash(text),
            word_count=len(text.split()),
            quality=safe_json(quality),
        )
        db.add(doc)

    return source.id


def _persist_docx(db: Session, file_id: int, filename: str, parsed: dict, *, tenant_id: int) -> int:
    """
    Persist DOCX content as one documents row.
    Returns source_id.
    """
    source = Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id)
    db.add(source)
    db.flush()

    text = strip_nul(parsed.get("full_text", "") or "")
    quality = run_all_checks(text)

    doc = Document(
        tenant_id=tenant_id,
        source_id=source.id,
        modality="text",
        title=filename,
        content=text,
        content_hash=compute_content_hash(text),
        word_count=len(text.split()),
        quality=safe_json(quality),
    )
    db.add(doc)

    return source.id


def _persist_image(db: Session, file_id: int, filename: str, parsed: dict, *, tenant_id: int) -> int:
    """
    Persist image OCR content as one documents row.
    Returns source_id.
    """
    source = Source(tenant_id=tenant_id, source_type="file", name=filename, file_id=file_id)
    db.add(source)
    db.flush()

    text = strip_nul(parsed.get("text", "") or "")
    modality = parsed.get("modality", "ocr")
    confidence = parsed.get("confidence")
    quality = run_all_checks(text)

    doc = Document(
        tenant_id=tenant_id,
        source_id=source.id,
        modality=modality,
        title=filename,
        content=text,
        content_hash=compute_content_hash(text),
        word_count=len(text.split()),
        extraction_confidence=confidence,
        quality=safe_json(quality),
    )
    db.add(doc)

    return source.id


def _strip_nul_dataframe(df):
    """Remove NUL characters from string cells and column names (PostgreSQL rejects them)."""
    if df is None:
        return df
    df = df.rename(columns=lambda c: strip_nul(c) if isinstance(c, str) else c)
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(lambda v: strip_nul(v) if isinstance(v, str) else v)
    return df


def _describe_persist_error(exc: Exception) -> str:
    """Content-free description of a persistence failure (see db.describe_exception_safely)."""
    from db import describe_exception_safely
    return describe_exception_safely(exc)


# ── Phase 1 Endpoints (unchanged contract, source_id added to response) ───────

def _build_validated_disk_target(cleaned_filename: str, fmt: str) -> tuple[str, Path]:
    """Generate a safe server-side filename and path in UPLOAD_DIR."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    raw_ext = Path(cleaned_filename).suffix.lower()
    validated_ext = raw_ext if raw_ext in ALLOWED_EXTENSIONS else f".{fmt}"
    if fmt == "image" and validated_ext not in ALLOWED_EXTENSIONS:
        validated_ext = ".png"
    disk_filename = f"{uuid.uuid4().hex}{validated_ext}"
    return disk_filename, UPLOAD_DIR / disk_filename


def _process_uploaded_file(
    disk_path: Path,
    disk_filename: str,
    cleaned_filename: str,
    fmt: str,
    content_type: str,
    tenant_id: int,
    db: Session,
    total_size: int,
) -> JSONResponse:
    """Parse, profile, optionally upload to Supabase Storage, and persist to DB."""
    tmp_path = str(disk_path)
    df = None
    parsed = None

    try:
        # ── 4. Parse ─────────────────────────────────────────────────────────
        if fmt == "csv":
            df = _strip_nul_dataframe(parse_csv(tmp_path))
            if df.empty or len(df.columns) == 0 or len(df) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded file contains no data (zero rows or zero columns).",
                )
            quality_report = profile_structured(df)

        elif fmt == "xlsx":
            df = _strip_nul_dataframe(parse_xlsx(tmp_path))
            if df.empty or len(df.columns) == 0 or len(df) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded file contains no data (zero rows or zero columns).",
                )
            quality_report = profile_structured(df)

        elif fmt == "pdf":
            parsed = strip_nul_deep(parse_pdf(tmp_path, defer_ocr=True))
            if parsed.get("page_count", 0) == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded PDF contains zero pages.",
                )
            quality_report = profile_unstructured(parsed, "pdf")

        elif fmt == "docx":
            parsed = strip_nul_deep(parse_docx(tmp_path))
            quality_report = profile_unstructured(parsed, "docx")

        elif fmt == "txt":
            # BOM-aware decoding (UTF-8 / UTF-8 BOM / UTF-16 LE / UTF-16 BE); NULs removed.
            parsed = parse_txt(tmp_path)
            quality_report = profile_unstructured(parsed, "txt")

        elif fmt == "image":
            parsed = strip_nul_deep(parse_image(tmp_path))
            quality_report = profile_unstructured(parsed, "image")

    except HTTPException:
        disk_path.unlink(missing_ok=True)
        raise
    except (pd.errors.EmptyDataError, pd.errors.ParserError):
        disk_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Failed to parse file: empty or invalid table format.",
        )
    except Exception as e:
        disk_path.unlink(missing_ok=True)
        error_id = uuid.uuid4().hex[:12]
        # Exception text from parsers can quote file content: log the type only.
        logger.warning("Failed to parse uploaded file (error_id=%s, format=%s): %s",
                       error_id, fmt, type(e).__name__)
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse uploaded file: corrupt or invalid file format. Reference: {error_id}",
        )

    # ── 4b. Upload to Supabase Storage when configured (remove local temp file) ─
    storage_key = None
    if is_supabase_storage_configured():
        storage_key = build_object_key(tenant_id, disk_filename)
        try:
            if total_size <= SUPABASE_STREAM_THRESHOLD_BYTES:
                upload_to_supabase(
                    storage_key,
                    disk_path.read_bytes(),
                    content_type=content_type or "application/octet-stream",
                )
            else:
                upload_file_to_supabase(
                    storage_key,
                    disk_path,
                    content_type=content_type or "application/octet-stream",
                )
        except Exception as e:
            logger.error("Supabase Storage upload failed for %s: %s", cleaned_filename, e)
            disk_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=502,
                detail="Failed to store document in Supabase Storage.",
            )
        disk_path.unlink(missing_ok=True)

    # ── 5/6. Persist file, report and content atomically ─────────────────────
    # All-or-nothing: any failure rolls back every row, removes the stored object
    # and the local file, and returns an error. Success always carries a source_id.
    persisters = {
        "csv": _persist_structured, "xlsx": _persist_structured,
        "pdf": _persist_pdf, "docx": _persist_docx, "txt": _persist_docx,
        "image": _persist_image,
    }
    try:
        file_record = FileRecord(tenant_id=tenant_id, filename=cleaned_filename, format=fmt)
        db.add(file_record)
        db.flush()

        safe_report = safe_json(quality_report)
        if isinstance(safe_report, dict):
            if storage_key:
                safe_report["_storage_key"] = storage_key
            elif disk_path is not None:
                safe_report["_local_path"] = str(disk_path)
        report_record = QualityReport(tenant_id=tenant_id, file_id=file_record.id, report=safe_report)
        db.add(report_record)
        db.flush()

        if fmt == "pdf" and isinstance(parsed, dict):
            parsed["_storage_key"] = storage_key
            parsed["_local_path"] = None if storage_key else str(disk_path)
        ocr_pending_count = len(parsed.get("ocr_pending_pages", [])) if isinstance(parsed, dict) else 0
        content = df if fmt in ("csv", "xlsx") else parsed
        source_id = persisters[fmt](db, file_record.id, cleaned_filename, content, tenant_id=tenant_id)
        if not source_id:
            raise RuntimeError("content persistence returned no source_id")
        db.flush()  # surface constraint / RLS / encoding errors before linking

        from db import Space, SpaceSource
        space = db.query(Space).filter(Space.tenant_id == tenant_id).first()
        if space:
            existing_ss = db.query(SpaceSource).filter(
                SpaceSource.tenant_id == tenant_id,
                SpaceSource.space_id == space.id,
                SpaceSource.source_id == source_id,
            ).first()
            if not existing_ss:
                db.add(SpaceSource(tenant_id=tenant_id, space_id=space.id, source_id=source_id))

        db.commit()
        db.refresh(file_record)
    except Exception as exc:
        db.rollback()
        if storage_key:
            delete_from_supabase(storage_key)
        disk_path.unlink(missing_ok=True)
        error_id = uuid.uuid4().hex[:12]
        logger.error(
            "Upload persistence failed (error_id=%s, tenant=%s, format=%s): %s",
            error_id, tenant_id, fmt, _describe_persist_error(exc),
        )
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save uploaded document. No data was stored. Reference: {error_id}",
        ) from None
    finally:
        df = None
        parsed = None
        if total_size > SUPABASE_STREAM_THRESHOLD_BYTES:
            gc.collect()

    # ── 7. Return (source_id added; all Phase 1 fields kept) ─────────────────
    return JSONResponse({
        "file_id":           file_record.id,
        "filename":          file_record.filename,
        "format":            file_record.format,
        "source_id":         source_id,        # NEW in Phase 2
        "status":            "ocr_pending" if ocr_pending_count > 0 else "ready",
        "ocr_pending_pages": ocr_pending_count,
        "quality_report":    safe_report,
    })


@app.post("/upload", summary="Upload a file and receive a quality report")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db:   Session    = Depends(get_db),
):
    """
    Accept a CSV, XLSX, PDF, DOCX, or image file.
    Streams the incoming file to disk in chunks to keep memory usage bounded.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)

    from auth.quotas import enforce_document_upload_quota
    enforce_document_upload_quota(db, auth, tenant_id)

    cleaned_filename = sanitize_filename(file.filename)
    fmt = detect_format(cleaned_filename)
    disk_filename, disk_path = _build_validated_disk_target(cleaned_filename, fmt)

    total_size = 0
    try:
        with open(disk_path, "wb") as out:
            while True:
                chunk = await file.read(UPLOAD_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > MAX_FILE_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds 20 MB limit ({total_size / 1e6:.1f} MB uploaded).",
                    )
                out.write(chunk)
    except Exception:
        disk_path.unlink(missing_ok=True)
        raise

    if total_size == 0:
        disk_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty (0 bytes).",
        )

    return _process_uploaded_file(
        disk_path=disk_path,
        disk_filename=disk_filename,
        cleaned_filename=cleaned_filename,
        fmt=fmt,
        content_type=file.content_type or "application/octet-stream",
        tenant_id=tenant_id,
        db=db,
        total_size=total_size,
    )


class ChunkedUploadInitRequest(BaseModel):
    filename: str
    total_size: Optional[int] = None
    content_type: Optional[str] = None


def _chunk_paths(upload_id: str) -> tuple[Path, Path]:
    if not _UPLOAD_ID_RE.match(upload_id):
        raise HTTPException(status_code=400, detail="Invalid upload_id.")
    chunk_dir = UPLOAD_DIR / "chunks"
    return chunk_dir / f"{upload_id}.json", chunk_dir / f"{upload_id}.part"


def _load_chunk_meta(meta_path: Path, part_path: Path, tenant_id: int) -> dict:
    if not meta_path.exists() or not part_path.exists():
        raise HTTPException(status_code=404, detail="Upload session not found or expired.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("tenant_id") != tenant_id:
        raise HTTPException(status_code=404, detail="Upload session not found or expired.")
    return meta


@app.post("/upload/init", summary="Initialize a chunked file upload")
def init_chunked_upload(
    body: ChunkedUploadInitRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    from auth.quotas import enforce_document_upload_quota
    enforce_document_upload_quota(db, auth, tenant_id)

    cleaned_filename = sanitize_filename(body.filename)
    fmt = detect_format(cleaned_filename)

    if body.total_size is not None:
        if body.total_size <= 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")
        if body.total_size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds 20 MB limit ({body.total_size / 1e6:.1f} MB declared).",
            )

    upload_id = uuid.uuid4().hex
    meta_path, part_path = _chunk_paths(upload_id)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    part_path.write_bytes(b"")
    meta_path.write_text(
        json.dumps(
            {
                "tenant_id": tenant_id,
                "filename": cleaned_filename,
                "format": fmt,
                "content_type": body.content_type or "application/octet-stream",
                "received_bytes": 0,
            }
        ),
        encoding="utf-8",
    )
    return {"upload_id": upload_id, "chunk_size": CLIENT_CHUNK_SIZE_BYTES}


@app.post("/upload/{upload_id}/chunk", summary="Append a chunk to a chunked upload")
async def upload_chunk(
    upload_id: str,
    chunk: UploadFile = File(...),
    index: Optional[int] = Form(None),
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
):
    tenant_id = require_tenant(auth)
    meta_path, part_path = _chunk_paths(upload_id)
    meta = _load_chunk_meta(meta_path, part_path, tenant_id)

    received = int(meta.get("received_bytes", 0))
    try:
        with open(part_path, "ab") as out:
            while True:
                buf = await chunk.read(UPLOAD_STREAM_CHUNK_BYTES)
                if not buf:
                    break
                received += len(buf)
                if received > MAX_FILE_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds 20 MB limit ({received / 1e6:.1f} MB uploaded).",
                    )
                out.write(buf)
    except HTTPException:
        meta_path.unlink(missing_ok=True)
        part_path.unlink(missing_ok=True)
        raise

    meta["received_bytes"] = received
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    return {"upload_id": upload_id, "index": index, "received_bytes": received}


@app.post("/upload/{upload_id}/complete", summary="Finalize a chunked upload and process the file")
def complete_chunked_upload(
    upload_id: str,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)

    meta_path, part_path = _chunk_paths(upload_id)
    meta = _load_chunk_meta(meta_path, part_path, tenant_id)

    from auth.quotas import enforce_document_upload_quota
    try:
        enforce_document_upload_quota(db, auth, tenant_id)
    except HTTPException:
        meta_path.unlink(missing_ok=True)
        part_path.unlink(missing_ok=True)
        raise

    meta_path.unlink(missing_ok=True)

    total_size = part_path.stat().st_size if part_path.exists() else 0
    if total_size == 0:
        part_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")

    cleaned_filename = meta["filename"]
    fmt = meta["format"]
    disk_filename, disk_path = _build_validated_disk_target(cleaned_filename, fmt)
    part_path.replace(disk_path)

    return _process_uploaded_file(
        disk_path=disk_path,
        disk_filename=disk_filename,
        cleaned_filename=cleaned_filename,
        fmt=fmt,
        content_type=meta.get("content_type") or "application/octet-stream",
        tenant_id=tenant_id,
        db=db,
        total_size=total_size,
    )


@app.delete("/upload/{upload_id}", summary="Abort and clean up a chunked upload")
def abort_chunked_upload(
    upload_id: str,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
):
    tenant_id = require_tenant(auth)
    meta_path, part_path = _chunk_paths(upload_id)
    if meta_path.exists() and part_path.exists():
        _load_chunk_meta(meta_path, part_path, tenant_id)
    meta_path.unlink(missing_ok=True)
    part_path.unlink(missing_ok=True)
    return {"status": "aborted", "upload_id": upload_id}


@app.get("/reports/{file_id}", summary="Get quality report by file ID")
def get_report(
    file_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return the saved quality report for the given file_id."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    report = (
        db.query(QualityReport)
        .filter(QualityReport.file_id == file_id, QualityReport.tenant_id == tenant_id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail=f"No report found for file_id={file_id}")

    file_rec = db.query(FileRecord).filter(FileRecord.id == file_id, FileRecord.tenant_id == tenant_id).first()

    return {
        "file_id":        file_id,
        "filename":       file_rec.filename if file_rec else None,
        "format":         file_rec.format   if file_rec else None,
        "uploaded_at":    str(file_rec.uploaded_at) if file_rec else None,
        "quality_report": report.report,
    }


@app.get("/reports", summary="List uploaded files with a short summary")
def list_reports(
    limit: int = 100,
    offset: int = 0,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Return uploaded files for the active tenant, each with a one-line summary of the quality report.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    safe_limit = max(1, min(limit, 500))
    safe_offset = max(0, offset)
    files = (
        db.query(FileRecord)
        .filter(FileRecord.tenant_id == tenant_id)
        .order_by(FileRecord.id.desc())
        .offset(safe_offset)
        .limit(safe_limit)
        .all()
    )

    file_ids = [f.id for f in files]
    reports_by_fid = {}
    if file_ids:
        for qr in db.query(QualityReport).filter(QualityReport.file_id.in_(file_ids)).all():
            reports_by_fid[qr.file_id] = qr.report or {}

    result = []
    for f in files:
        report = reports_by_fid.get(f.id, {})

        issues     = report.get("issues", [])
        row_count  = report.get("row_count", None)
        word_count = report.get("word_count", None)

        if row_count is not None:
            summary = f"{row_count} rows | {len(issues)} issue(s) flagged"
        elif word_count is not None:
            summary = f"{word_count} words | {len(issues)} issue(s) flagged"
        else:
            summary = f"{len(issues)} issue(s) flagged"

        result.append({
            "file_id":     f.id,
            "filename":    f.filename,
            "format":      f.format,
            "uploaded_at": str(f.uploaded_at),
            "summary":     summary,
        })

    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

