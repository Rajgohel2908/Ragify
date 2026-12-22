"""
routers/indexing.py — Indexing management endpoints for Phase 4 baseline RAG.

POST /sources/{id}/index         — Queue async bounded-batch indexing (HTTP 202)
GET  /sources/{id}/index-runs    — List all index runs for a source
GET  /index-runs/{id}            — Poll status and progress of a single index run
GET  /index-runs/{id}/chunks     — Preview chunks with metadata (no embeddings)
"""

from concurrent.futures import ThreadPoolExecutor
import gc
import os
from pathlib import Path
import tempfile
import threading
from typing import Optional, List
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

import config
from db import SessionLocal, get_db, set_tenant_context, Source, Document, Record, SourceVersion, IndexRun, Chunk, DocumentOverride, safe_json, new_error_reference, describe_exception_safely
import logging

logger = logging.getLogger(__name__)
from auth.dependencies import AuthContext, get_current_auth, require_role, require_tenant
from indexing.chunker import chunk_active_source_content
from indexing.embedder import get_embedder, release_embedder_model

router = APIRouter()

# Bounded single-worker executor: serializes background indexing jobs so Render's
# 512 MB container never runs two FastEmbed/chunking jobs concurrently.
_INDEX_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ragify-indexer")
_PROCESS_STARTED_AT = datetime.utcnow()
_ACTIVE_RUN_IDS: set = set()
_ACTIVE_RUNS_LOCK = threading.Lock()

INDEX_BATCH_SIZE = 8
DOC_STREAM_BATCH = 2
REC_STREAM_BATCH = 100


def _trim_memory() -> None:
    """Collect Python garbage and ask Linux glibc to release freed heap pages to the OS."""
    gc.collect()
    if os.name == "posix":
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass


def _get_process_rss_mb() -> float:
    """Return current process RSS in MB without requiring external dependencies."""
    if os.name == "posix":
        try:
            with open("/proc/self/status", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = float(line.split()[1])
                        return kb / 1024.0
        except Exception:
            pass
    try:
        import psutil
        return float(psutil.Process(os.getpid()).memory_info().rss) / (1024.0 * 1024.0)
    except Exception:
        pass
    try:
        import resource
        max_rss = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        # Linux reports KB; macOS reports bytes.
        return max_rss / (1024.0 * 1024.0) if max_rss > 10_000_000 else max_rss / 1024.0
    except Exception:
        return 0.0


def _flush_log_handlers() -> None:
    for h in logging.getLogger().handlers:
        try:
            h.flush()
        except Exception:
            pass
    for h in logger.handlers:
        try:
            h.flush()
        except Exception:
            pass


def _log_memory(
    stage: str,
    *,
    run_id: int,
    source_id: int,
    pages: int = 0,
    chunks: int = 0,
    batch: int = 0,
) -> float:
    """Emit a flushed structured RSS memory log without document contents or secrets."""
    rss_mb = _get_process_rss_mb()
    logger.info(
        "Indexing memory [stage=%s, run_id=%s, source_id=%s, rss_mb=%.1f, pages=%d, chunks=%d, batch=%d]",
        stage, run_id, source_id, rss_mb, pages, chunks, batch,
    )
    _flush_log_handlers()
    return rss_mb


class IndexRequest(BaseModel):
    version: Optional[int] = None
    chunk_size: Optional[int] = None
    chunk_overlap: Optional[int] = None
    chunk_strategy: Optional[str] = "paragraph"
    chunker_version: Optional[str] = None
    rechunk: bool = False


def create_rechunk_source_version(
    db: Session,
    source_id: int,
    base_version: int,
    note: str = "rechunk",
) -> int:
    """
    Create a new immutable SourceVersion when re-chunking, cloning active Document and
    Record rows from `base_version` to `new_version` without modifying prior version data.
    """
    max_ver = (
        db.query(func.max(SourceVersion.version_no))
        .filter(SourceVersion.source_id == source_id)
        .scalar()
    )
    new_version = (int(max_ver) if max_ver is not None else int(base_version)) + 1
    base_sv = (
        db.query(SourceVersion)
        .filter(SourceVersion.source_id == source_id, SourceVersion.version_no == base_version)
        .first()
    )
    source = db.query(Source).filter(Source.id == source_id).first()
    t_id = source.tenant_id if source else (base_sv.tenant_id if base_sv else 1)

    new_sv = SourceVersion(
        tenant_id=t_id,
        source_id=source_id,
        version_no=new_version,
        parent_version=base_version,
        note=note,
        profile=dict(base_sv.profile) if (base_sv and isinstance(base_sv.profile, dict)) else {},
    )
    db.add(new_sv)

    active_docs = (
        db.query(Document)
        .filter(Document.source_id == source_id, Document.version_no == base_version, Document.status == "active")
        .order_by(Document.id.asc())
        .all()
    )
    for d in active_docs:
        db.add(Document(
            tenant_id=d.tenant_id,
            source_id=d.source_id,
            modality=d.modality,
            title=d.title,
            url=d.url,
            page_number=d.page_number,
            content=d.content,
            content_hash=d.content_hash,
            word_count=d.word_count,
            extraction_confidence=d.extraction_confidence,
            published_at=d.published_at,
            metadata_=dict(d.metadata_) if isinstance(d.metadata_, dict) else {},
            quality=dict(d.quality) if isinstance(d.quality, dict) else {},
            version_no=new_version,
            status="active",
        ))

    active_recs = (
        db.query(Record)
        .filter(Record.source_id == source_id, Record.version_no == base_version, Record.status == "active")
        .order_by(Record.id.asc())
        .all()
    )
    for r in active_recs:
        db.add(Record(
            tenant_id=r.tenant_id,
            source_id=r.source_id,
            row_index=r.row_index,
            data=dict(r.data) if isinstance(r.data, dict) else r.data,
            version_no=new_version,
            status="active",
            metadata_=dict(r.metadata_) if isinstance(r.metadata_, dict) else {},
        ))

    db.commit()
    from generation.cache import invalidate_semantic_cache
    invalidate_semantic_cache(db, tenant_id=t_id, source_id=source_id)
    return new_version


# Run lifecycle guarantees (no schema change needed):
#   * A run's chunks are inserted in the SAME transaction that flips it to 'completed',
#     so a killed process can never leave visible partial chunks.
#   * Every status change out of 'running' is a compare-and-set (UPDATE ... WHERE
#     status = 'running'): a run is completed OR failed exactly once, and a late
#     completion can never overwrite a failure (or vice versa).
#   * A run refuses to complete after MAX_RUN_DURATION. Only runs older than
#     STALE_RUN_AFTER (> MAX_RUN_DURATION) are reaped, so the reaper only ever fails
#     runs that could no longer complete anyway: it cannot cut short a live job.
MAX_RUN_DURATION = timedelta(hours=6)
STALE_RUN_AFTER = MAX_RUN_DURATION + timedelta(minutes=30)
INTERRUPTED_RUN_ERROR = "Indexing was interrupted before completion."
RUN_TOO_LONG_ERROR = "Indexing exceeded the maximum run duration."


class IndexRunNoLongerActive(RuntimeError):
    """The run left 'running' (reaped or failed elsewhere) before this job completed it."""


def _transition_run(db: Session, run_id: int, **values) -> bool:
    """Compare-and-set a run out of 'running'. Returns True if this call changed it."""
    updated = (
        db.query(IndexRun)
        .filter(IndexRun.id == run_id, IndexRun.status == "running")
        .update(values, synchronize_session=False)
    )
    return updated == 1


def reap_stale_index_runs(db: Session, source_id: int) -> int:
    """Fail a source's abandoned 'running' runs (older than STALE_RUN_AFTER) and drop their chunks."""
    cutoff = datetime.utcnow() - STALE_RUN_AFTER
    candidates = [
        r[0] for r in db.query(IndexRun.id).filter(
            IndexRun.source_id == source_id,
            IndexRun.status == "running",
            IndexRun.created_at < cutoff,
        ).all()
    ]
    reaped = []
    now = datetime.utcnow()
    for run_id in candidates:
        if _transition_run(db, run_id, status="failed", error=INTERRUPTED_RUN_ERROR, finished_at=now):
            reaped.append(run_id)
    if reaped:
        db.query(Chunk).filter(Chunk.index_run_id.in_(reaped)).delete(synchronize_session=False)
    db.commit()
    if reaped:
        logger.warning("Marked %d interrupted index run(s) failed for source %s", len(reaped), source_id)
    return len(reaped)


def _serialize_run(run: IndexRun) -> dict:
    return {
        "id": run.id,
        "source_id": run.source_id,
        "source_version": run.source_version,
        "embed_model": run.embed_model,
        "embed_dim": run.embed_dim,
        "chunk_size": run.chunk_size,
        "chunk_overlap": run.chunk_overlap,
        "chunker_version": getattr(run, "chunker_version", "chunker-v1"),
        "chunk_count": run.chunk_count,
        "status": run.status,
        "error": run.error,
        "created_at": str(run.created_at),
        "finished_at": str(run.finished_at) if run.finished_at else None,
    }


def _get_session_factory():
    return SessionLocal


def _flush_chunk_batch(
    db: Session,
    embedder,
    run_id: int,
    tenant_id: int,
    source_id: int,
    batch: List[dict],
    total_chunks_so_far: int,
    started: datetime,
    batch_num: int = 1,
) -> None:
    """Embed and persist one bounded batch of chunks, updating run progress."""
    if not batch:
        return
    if datetime.utcnow() - started > MAX_RUN_DURATION:
        raise IndexRunNoLongerActive(RUN_TOO_LONG_ERROR)
    still_running = (
        db.query(IndexRun.id)
        .filter(IndexRun.id == run_id, IndexRun.status == "running")
        .first()
    )
    if not still_running:
        raise IndexRunNoLongerActive(f"Index run {run_id} is no longer running.")

    texts = [c.get("embedded_content") or c["content"] for c in batch]
    _log_memory("before_embed_batch", run_id=run_id, source_id=source_id, chunks=total_chunks_so_far, batch=batch_num)
    logger.info(
        "Embedding batch started (run_id=%s, source_id=%s, batch=%d, batch_size=%d, total_after=%d)",
        run_id, source_id, batch_num, len(texts), total_chunks_so_far,
    )
    embeddings = embedder.embed_documents(texts)
    del texts
    _log_memory("after_embed_batch", run_id=run_id, source_id=source_id, chunks=total_chunks_so_far, batch=batch_num)
    logger.info(
        "Embedding batch completed (run_id=%s, source_id=%s, batch=%d, batch_size=%d)",
        run_id, source_id, batch_num, len(embeddings),
    )

    from indexing.injection_detector import detect_chunk_injection

    added_chunks = []
    quarantine_enabled = bool(getattr(config, "INGEST_QUARANTINE_INJECTIONS", True))
    for c_data, emb in zip(batch, embeddings):
        c_meta = dict(c_data.get("metadata") or {})
        inj = detect_chunk_injection(c_data["content"]) if c_data.get("record_id") is None else {"suspicious": False, "origin_flag": "clean", "score": 0.0, "matched_patterns": []}
        origin_flag = c_data.get("origin_flag") or c_meta.get("origin_flag") or inj["origin_flag"]
        is_quar = bool(c_data.get("quarantined") or c_meta.get("quarantined") or (quarantine_enabled and origin_flag == "injection_suspect"))
        if origin_flag == "injection_suspect":
            c_meta["origin_flag"] = origin_flag
            c_meta["quarantined"] = is_quar
            c_meta["injection_score"] = inj["score"]
            c_meta["injection_patterns"] = inj["matched_patterns"]
        ch = Chunk(
            tenant_id=tenant_id,
            index_run_id=run_id,
            source_id=source_id,
            document_id=c_data["document_id"],
            record_id=c_data["record_id"],
            chunk_index=c_data["chunk_index"],
            content=c_data["content"],
            content_hash=c_data["content_hash"],
            token_estimate=c_data["token_estimate"],
            embedding=emb,
            source_version=int(c_data.get("source_version") or c_meta.get("source_version") or 1),
            section_id=c_data.get("section_id") or c_meta.get("section_id"),
            heading_path=c_data.get("heading_path") or c_meta.get("heading_path"),
            origin=c_data.get("origin") or c_meta.get("origin") or "native_text",
            origin_confidence=c_data.get("origin_confidence") if c_data.get("origin_confidence") is not None else c_meta.get("origin_confidence"),
            origin_flag=origin_flag,
            quarantined=is_quar,
            chunker_version=c_data.get("chunker_version") or c_meta.get("chunker_version") or "chunker-v1",
            metadata_=safe_json(c_meta),
        )
        db.add(ch)
        added_chunks.append(ch)
    del embeddings
    db.flush()
    updated = (
        db.query(IndexRun)
        .filter(IndexRun.id == run_id, IndexRun.status == "running")
        .update({"chunk_count": total_chunks_so_far}, synchronize_session=False)
    )
    if updated != 1:
        db.rollback()
        raise IndexRunNoLongerActive(f"Index run {run_id} is no longer running.")
    db.commit()
    logger.info(
        "Database batch commit completed (run_id=%s, source_id=%s, batch=%d, chunk_count=%d)",
        run_id, source_id, batch_num, total_chunks_so_far,
    )
    # Expunge only the chunks from this batch so caller session objects (e.g. EvalSuite) stay attached.
    from sqlalchemy import inspect as sa_inspect
    for ch in added_chunks:
        if sa_inspect(ch).session is not None:
            db.expunge(ch)
    del added_chunks
    _trim_memory()
    _log_memory("db_persist", run_id=run_id, source_id=source_id, chunks=total_chunks_so_far, batch=batch_num)


def _resolve_pending_pdf_ocr(
    db: Session,
    run_id: int,
    source_id: int,
    target_version: int,
    started: datetime,
) -> None:
    """
    Execute deferred OCR sequentially for any 'ocr_pending' PDF pages in this source/version.
    Updates each Document row idempotently in its own transaction so retries never re-OCR
    already-completed pages, and page failures never block other extractable pages.
    """
    pending_rows = (
        db.query(Document.id, Document.page_number, Document.metadata_)
        .filter(
            Document.source_id == source_id,
            Document.version_no == target_version,
            Document.status == "active",
            Document.modality == "ocr_pending",
        )
        .order_by(Document.page_number.asc(), Document.id.asc())
        .all()
    )
    if not pending_rows:
        return

    # On 512 MB Render instances, unload any previously loaded FastEmbed ONNX model before PDF OCR.
    if config.IS_RENDER or not config.WARMUP_MODELS:
        if release_embedder_model():
            _trim_memory()

    _log_memory("before_pending_pdf_ocr", run_id=run_id, source_id=source_id, pages=len(pending_rows))
    logger.info(
        "Deferred PDF OCR started (run_id=%s, source_id=%s, pending_pages=%d)",
        run_id, source_id, len(pending_rows),
    )

    storage_key = None
    local_path = None
    for _, _, meta in pending_rows:
        if isinstance(meta, dict):
            storage_key = storage_key or meta.get("storage_key")
            local_path = local_path or meta.get("local_path")

    tmp_download: Optional[Path] = None
    pdf_path: Optional[str] = None
    try:
        if storage_key:
            from storage import download_file_from_supabase
            fd, tmp_name = tempfile.mkstemp(suffix=".pdf")
            os.close(fd)
            tmp_download = Path(tmp_name)
            download_file_from_supabase(storage_key, tmp_download)
            pdf_path = str(tmp_download)
        elif local_path and os.path.exists(local_path):
            pdf_path = local_path

        if not pdf_path:
            raise RuntimeError("Original PDF file is unavailable for deferred OCR.")

        import fitz
        from parsers.image_parser import GeminiOCRError, TesseractUnavailableError
        from parsers.pdf_parser import ocr_pdf_page
        from profiler.text_quality import compute_content_hash, run_all_checks

        fitz_doc = fitz.open(pdf_path)
        seen_page_ocr: dict = {}
        try:
            for page_idx, (doc_id, page_no, _) in enumerate(pending_rows):
                if page_idx > 0 and page_idx % 10 == 0:
                    fitz_doc.close()
                    fitz.TOOLS.store_shrink(100)
                    gc.collect()
                    fitz_doc = fitz.open(pdf_path)
                if len(seen_page_ocr) >= 8:
                    seen_page_ocr.clear()
                if datetime.utcnow() - started > MAX_RUN_DURATION:
                    raise IndexRunNoLongerActive(RUN_TOO_LONG_ERROR)
                still_running = (
                    db.query(IndexRun.id)
                    .filter(IndexRun.id == run_id, IndexRun.status == "running")
                    .first()
                )
                if not still_running:
                    raise IndexRunNoLongerActive(f"Index run {run_id} is no longer running.")

                doc = None
                try:
                    doc = db.query(Document).filter(Document.id == doc_id).first()
                    if not doc or doc.modality != "ocr_pending":
                        continue

                    p_num = int(page_no or 1)
                    try:
                        ocr_res = ocr_pdf_page(fitz_doc, p_num, seen_page_ocr=seen_page_ocr)
                        ocr_text = (ocr_res.get("text") or "").replace("\x00", "").strip()
                        existing_text = (doc.content or "").replace("\x00", "").strip()
                        combined = f"{existing_text}\n{ocr_text}".strip() if existing_text and ocr_text else (ocr_text or existing_text)

                        doc.content = combined
                        doc.content_hash = compute_content_hash(combined)
                        doc.word_count = len(combined.split())
                        doc.modality = ocr_res.get("modality", "ocr")
                        doc.extraction_confidence = ocr_res.get("confidence")
                        doc.quality = safe_json(run_all_checks(combined))
                        doc.metadata_ = {}
                        db.commit()
                        logger.info(
                            "Deferred PDF OCR page completed (run_id=%s, doc_id=%s, page=%d, chars=%d, modality=%s)",
                            run_id, doc_id, p_num, len(combined), doc.modality,
                        )
                    except (GeminiOCRError, TesseractUnavailableError) as exc:
                        db.rollback()
                        doc = db.query(Document).filter(Document.id == doc_id).first()
                        if doc:
                            doc.modality = "ocr_failed"
                            doc.status = "quarantined"
                            doc.metadata_ = safe_json({"ocr_failed": True, "quarantine_reason": str(exc)})
                            db.commit()
                        logger.warning(
                            "Deferred PDF OCR page failed (run_id=%s, doc_id=%s, page=%d): %s",
                            run_id, doc_id, p_num, str(exc),
                        )
                    except Exception as exc:
                        db.rollback()
                        doc = db.query(Document).filter(Document.id == doc_id).first()
                        if doc:
                            doc.modality = "ocr_failed"
                            doc.status = "quarantined"
                            doc.metadata_ = safe_json({"ocr_failed": True, "quarantine_reason": f"OCR failed ({type(exc).__name__})."})
                            db.commit()
                        logger.warning(
                            "Deferred PDF OCR page error (run_id=%s, doc_id=%s, page=%d): %s",
                            run_id, doc_id, p_num, type(exc).__name__,
                        )
                finally:
                    if doc is not None:
                        from sqlalchemy import inspect as sa_inspect
                        if sa_inspect(doc).session is not None:
                            db.expunge(doc)
                    fitz.TOOLS.store_shrink(100)
                    _trim_memory()
        finally:
            fitz_doc.close()
            _trim_memory()
    finally:
        if tmp_download is not None:
            tmp_download.unlink(missing_ok=True)
        _log_memory("after_pending_pdf_ocr", run_id=run_id, source_id=source_id, pages=len(pending_rows))


def perform_indexing(
    db: Session,
    source_id: int,
    version: Optional[int] = None,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    chunk_strategy: Optional[str] = "paragraph",
    existing_run_id: Optional[int] = None,
    chunker_version: Optional[str] = None,
    rechunk: bool = False,
) -> IndexRun:
    """
    Perform indexing of active content for a source version into pgvector
    using bounded document/record streaming and embedding batches.
    Reusable by the async indexing worker, batch indexer, and Phase 6B recommender.
    """
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    source_name = source.name
    source_type = source.source_type
    t_id = source.tenant_id   # verified parent source (NOT NULL)

    c_size = chunk_size if chunk_size is not None else config.CHUNK_SIZE
    c_overlap = chunk_overlap if chunk_overlap is not None else config.CHUNK_OVERLAP
    eff_chunker_ver = chunker_version or getattr(config, "CHUNKER_VERSION", "chunker-v2-tok")

    if version is not None:
        target_version = version
    else:
        latest_ver = (
            db.query(func.max(SourceVersion.version_no))
            .filter(SourceVersion.source_id == source_id)
            .scalar()
        )
        target_version = latest_ver if latest_ver is not None else 1

    if existing_run_id is not None:
        run_id = existing_run_id
        run = db.query(IndexRun).filter(IndexRun.id == run_id, IndexRun.source_id == source_id).first()
        if not run:
            raise HTTPException(status_code=404, detail=f"Index run {run_id} not found.")
        if getattr(run, "chunker_version", None):
            eff_chunker_ver = run.chunker_version
    else:
        reap_stale_index_runs(db, source_id)
        if version is None:
            prev_completed = (
                db.query(IndexRun)
                .filter(
                    IndexRun.source_id == source_id,
                    IndexRun.source_version == target_version,
                    IndexRun.status == "completed",
                )
                .order_by(IndexRun.id.desc())
                .first()
            )
            params_changed = bool(
                prev_completed
                and (
                    getattr(prev_completed, "chunker_version", "chunker-v1") != eff_chunker_ver
                    or prev_completed.chunk_size != c_size
                    or prev_completed.chunk_overlap != c_overlap
                )
            )
            if rechunk or params_changed:
                target_version = create_rechunk_source_version(
                    db,
                    source_id=source_id,
                    base_version=target_version,
                    note=f"rechunk:{eff_chunker_ver}",
                )

        # 1. Create index_runs row in 'running' status
        run = IndexRun(
            tenant_id=t_id,
            source_id=source_id,
            source_version=target_version,
            embed_model=config.EMBED_MODEL,
            embed_dim=config.EMBED_DIM_COLUMN,
            chunk_size=c_size,
            chunk_overlap=c_overlap,
            chunk_count=0,
            chunker_version=eff_chunker_ver,
            status="running",
            error=None,
        )
        db.add(run)
        try:
            db.commit()
            db.refresh(run)
        except Exception:
            # Nothing was persisted. Roll back so the pending run cannot be flushed by a
            # later commit (leaving it 'running' forever) and the session stays usable.
            db.rollback()
            raise
        # Captured now: a failed flush expires `run`, and reading run.id before rollback()
        # would raise PendingRollbackError.
        run_id = run.id

    started = datetime.utcnow()

    try:
        active_doc_count = (
            db.query(func.count(Document.id))
            .filter(
                Document.source_id == source_id,
                Document.version_no == target_version,
                Document.status == "active",
            )
            .scalar()
            or 0
        )
        active_rec_count = (
            db.query(func.count(Record.id))
            .filter(
                Record.source_id == source_id,
                Record.version_no == target_version,
                Record.status == "active",
            )
            .scalar()
            or 0
        )
        logger.info(
            "Indexing started (run_id=%s, source_id=%s, version=%s, active_docs=%d, active_records=%d)",
            run_id, source_id, target_version, active_doc_count, active_rec_count,
        )

        # 1b. Resolve any deferred scanned-PDF OCR pages BEFORE loading FastEmbed (~200 MB RSS)
        _resolve_pending_pdf_ocr(db, run_id, source_id, target_version, started)

        # 1c. Auto-detect Hindi/Hinglish content to pick multilingual-e5-small when enabled
        from indexing.reembed import choose_default_embed_model_for_source
        sample_doc_rows = (
            db.query(Document.content)
            .filter(
                Document.source_id == source_id,
                Document.version_no == target_version,
                Document.status == "active",
            )
            .limit(20)
            .all()
        )
        sample_texts = [r[0] for r in sample_doc_rows if r and r[0]]
        if not sample_texts and active_rec_count > 0:
            sample_rec_rows = (
                db.query(Record.data)
                .filter(
                    Record.source_id == source_id,
                    Record.version_no == target_version,
                    Record.status == "active",
                )
                .limit(20)
                .all()
            )
            sample_texts = [str(r[0]) for r in sample_rec_rows if r and r[0]]
        eff_embed_model = choose_default_embed_model_for_source(sample_texts)
        if eff_embed_model != config.EMBED_MODEL:
            run_row = db.query(IndexRun).filter(IndexRun.id == run_id).first()
            if run_row is not None:
                run_row.embed_model = eff_embed_model
            source_row = db.query(Source).filter(Source.id == source_id).first()
            if source_row is not None and not getattr(source_row, "active_embed_model", None):
                source_row.active_embed_model = eff_embed_model
            db.commit()

        _log_memory("before_load_embedder", run_id=run_id, source_id=source_id)
        embedder = get_embedder(model_name=eff_embed_model)
        if hasattr(embedder, "_ensure_loaded"):
            embedder._ensure_loaded()
        config.validate_embed_dim(embedder.dimension)
        _log_memory("after_load_embedder", run_id=run_id, source_id=source_id)

        from sqlalchemy import inspect as sa_inspect
        seen_hashes: set = set()
        total_chunks = 0
        batch_num = 0
        processed_pages = 0
        pending_batch: List[dict] = []

        # 2. Stream ACTIVE documents in bounded batches (keeps peak RAM flat on 512 MB)
        last_doc_id = 0
        while True:
            docs = (
                db.query(Document)
                .filter(
                    Document.source_id == source_id,
                    Document.version_no == target_version,
                    Document.status == "active",
                    Document.id > last_doc_id,
                )
                .order_by(Document.id.asc())
                .limit(DOC_STREAM_BATCH)
                .all()
            )
            if not docs:
                break
            last_doc_id = docs[-1].id

            for d in docs:
                logger.info(
                    "Document extraction check (run_id=%s, source_id=%s, doc_id=%s, page=%s, modality=%s, chars=%d)",
                    run_id, source_id, d.id, d.page_number, d.modality, len(d.content or ""),
                )

            doc_ids = [d.id for d in docs]
            overrides_list = (
                db.query(DocumentOverride)
                .filter(DocumentOverride.document_id.in_(doc_ids))
                .all()
            )
            overrides_map = {o.document_id: o for o in overrides_list}

            doc_chunks = chunk_active_source_content(
                source_id=source_id,
                source_name=source_name,
                source_type=source_type,
                source_version=target_version,
                documents=docs,
                records=[],
                chunk_size=c_size,
                chunk_overlap=c_overlap,
                overrides=overrides_map,
                chunk_strategy=chunk_strategy or "paragraph",
                seen_hashes=seen_hashes,
                start_chunk_index=total_chunks + len(pending_batch),
                chunker_version=eff_chunker_ver,
                embed_model=eff_embed_model,
            )
            logger.info(
                "Chunks generated for document batch (run_id=%s, source_id=%s, doc_count=%d, chunks=%d)",
                run_id, source_id, len(docs), len(doc_chunks),
            )
            processed_pages += len(docs)
            _log_memory("chunk_generation", run_id=run_id, source_id=source_id, pages=processed_pages, chunks=total_chunks + len(pending_batch), batch=batch_num)
            for c_data in doc_chunks:
                pending_batch.append(c_data)
                if len(pending_batch) >= INDEX_BATCH_SIZE:
                    batch_num += 1
                    total_chunks += len(pending_batch)
                    _flush_chunk_batch(
                        db, embedder, run_id, t_id, source_id,
                        pending_batch, total_chunks, started, batch_num=batch_num,
                    )
                    pending_batch = []
            for d in docs:
                if sa_inspect(d).session is not None:
                    db.expunge(d)
            for o in overrides_list:
                if sa_inspect(o).session is not None:
                    db.expunge(o)
            del docs, overrides_list, overrides_map, doc_chunks

        # 3. Stream ACTIVE structured records in bounded batches
        last_rec_id = 0
        while True:
            recs = (
                db.query(Record)
                .filter(
                    Record.source_id == source_id,
                    Record.version_no == target_version,
                    Record.status == "active",
                    Record.id > last_rec_id,
                )
                .order_by(Record.id.asc())
                .limit(REC_STREAM_BATCH)
                .all()
            )
            if not recs:
                break
            last_rec_id = recs[-1].id

            rec_chunks = chunk_active_source_content(
                source_id=source_id,
                source_name=source_name,
                source_type=source_type,
                source_version=target_version,
                documents=[],
                records=recs,
                chunk_size=c_size,
                chunk_overlap=c_overlap,
                overrides=None,
                chunk_strategy=chunk_strategy or "paragraph",
                seen_hashes=seen_hashes,
                start_chunk_index=total_chunks + len(pending_batch),
                chunker_version=eff_chunker_ver,
                embed_model=eff_embed_model,
            )
            _log_memory("chunk_generation", run_id=run_id, source_id=source_id, pages=processed_pages, chunks=total_chunks + len(pending_batch), batch=batch_num)
            for c_data in rec_chunks:
                pending_batch.append(c_data)
                if len(pending_batch) >= INDEX_BATCH_SIZE:
                    batch_num += 1
                    total_chunks += len(pending_batch)
                    _flush_chunk_batch(
                        db, embedder, run_id, t_id, source_id,
                        pending_batch, total_chunks, started, batch_num=batch_num,
                    )
                    pending_batch = []
            for rec in recs:
                if sa_inspect(rec).session is not None:
                    db.expunge(rec)
            del recs, rec_chunks

        # Flush any trailing partial batch (< INDEX_BATCH_SIZE)
        if pending_batch:
            batch_num += 1
            total_chunks += len(pending_batch)
            _flush_chunk_batch(
                db, embedder, run_id, t_id, source_id,
                pending_batch, total_chunks, started, batch_num=batch_num,
            )
            pending_batch = []

        # Never silently mark a run 'completed' with 0 chunks (empty extraction or OCR failure)
        if total_chunks == 0:
            ocr_failed_exists = (
                db.query(Document.id)
                .filter(
                    Document.source_id == source_id,
                    Document.version_no == target_version,
                    Document.modality == "ocr_failed",
                )
                .first()
                is not None
            )
            if ocr_failed_exists:
                raise RuntimeError("OCR extraction failed for all pages; no indexable text was produced.")
            raise RuntimeError("No extractable text or active content was found to index.")

        # 4. Invalidate caches before flipping status to 'completed' so immediate readers never see stale caches
        if datetime.utcnow() - started > MAX_RUN_DURATION:
            raise IndexRunNoLongerActive(RUN_TOO_LONG_ERROR)
        from generation.cache import invalidate_semantic_cache
        from retrieval.lexical import get_lexical_retriever
        invalidate_semantic_cache(db, tenant_id=t_id, source_id=source_id)
        try:
            all_src_runs = [r[0] for r in db.query(IndexRun.id).filter(IndexRun.source_id == source_id).all()]
            lex = get_lexical_retriever()
            if hasattr(lex, "invalidate_runs"):
                lex.invalidate_runs(all_src_runs or [run_id])
        except Exception:
            pass
        _log_memory("worker_complete", run_id=run_id, source_id=source_id, pages=processed_pages, chunks=total_chunks, batch=batch_num)
        if not _transition_run(db, run_id, status="completed",
                               chunk_count=total_chunks, finished_at=datetime.utcnow()):
            raise IndexRunNoLongerActive(f"Index run {run_id} is no longer running.")
        db.commit()
        logger.info(
            "Index run status transition (run_id=%s, source_id=%s, status=running->completed, chunk_count=%d)",
            run_id, source_id, total_chunks,
        )
        completed_run = db.query(IndexRun).filter(IndexRun.id == run_id).first()
        return completed_run

    except Exception as e:
        # Never persist/return str(e): SQLAlchemy errors embed chunk text (bound parameters).
        ref = new_error_reference()
        err_cat = describe_exception_safely(e)
        logger.error("Indexing failed (ref=%s, source=%s): %s", ref, source_id, err_cat)
        _log_memory("worker_failure", run_id=run_id, source_id=source_id)
        try:
            db.rollback()
            # Always drop partial chunks for this run; only flip status if still 'running'
            # so a reaped run keeps its "interrupted" error.
            db.query(Chunk).filter(Chunk.index_run_id == run_id).delete(synchronize_session=False)
            _transition_run(
                db,
                run_id,
                status="failed",
                error=f"Indexing failed. Reference: {ref} ({err_cat})",
                finished_at=datetime.utcnow(),
            )
            db.commit()
        except Exception as cleanup_exc:
            # The run stays 'running'; reap_stale_index_runs() fails it on a later attempt.
            db.rollback()
            logger.error(
                "Could not mark index run %s failed (ref=%s): %s",
                run_id, ref, describe_exception_safely(cleanup_exc),
            )
        raise


def _reap_if_orphaned_by_restart(db: Session, run: IndexRun) -> bool:
    """
    If a run is 'running', was created before this server process booted, and is not
    tracked in _ACTIVE_RUN_IDS, the process that owned it terminated (e.g. Render OOM/restart).
    Mark it failed and drop any partial chunks so retries and polling never hang.
    """
    if run.status != "running":
        return False
    with _ACTIVE_RUNS_LOCK:
        is_active_here = run.id in _ACTIVE_RUN_IDS
    if is_active_here:
        return False
    if run.created_at is None or run.created_at >= _PROCESS_STARTED_AT:
        return False
    if _transition_run(
        db,
        run.id,
        status="failed",
        error=INTERRUPTED_RUN_ERROR,
        finished_at=datetime.utcnow(),
    ):
        db.query(Chunk).filter(Chunk.index_run_id == run.id).delete(synchronize_session=False)
        db.commit()
        db.refresh(run)
        logger.warning("Marked orphaned pre-restart index run %s failed for source %s", run.id, run.source_id)
        return True
    return False


def _run_indexing_background(
    run_id: int,
    tenant_id: int,
    source_id: int,
    version: int,
    chunk_size: int,
    chunk_overlap: int,
    chunk_strategy: str,
    chunker_version: Optional[str] = None,
) -> None:
    """Background worker entrypoint for async POST /sources/{id}/index."""
    logger.info("Background indexing worker started (run_id=%s, source_id=%s, version=%s)", run_id, source_id, version)
    _log_memory("worker_start", run_id=run_id, source_id=source_id)
    session_factory = _get_session_factory()
    db = session_factory()
    try:
        set_tenant_context(db, tenant_id)
        perform_indexing(
            db=db,
            source_id=source_id,
            version=version,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            chunk_strategy=chunk_strategy,
            existing_run_id=run_id,
            chunker_version=chunker_version,
        )
    except BaseException as exc:
        # Ensure run_id is never left permanently 'running' even if perform_indexing
        # raised before its inner try/except (or on thread cancellation).
        ref = new_error_reference()
        err_cat = describe_exception_safely(exc)
        logger.error("Background indexing worker failed (ref=%s, run=%s): %s", ref, run_id, err_cat)
        _log_memory("worker_failure", run_id=run_id, source_id=source_id)
        try:
            db.rollback()
            db.query(Chunk).filter(Chunk.index_run_id == run_id).delete(synchronize_session=False)
            _transition_run(
                db,
                run_id,
                status="failed",
                error=f"Indexing failed. Reference: {ref} ({err_cat})",
                finished_at=datetime.utcnow(),
            )
            db.commit()
        except Exception as cleanup_exc:
            db.rollback()
            logger.error(
                "Background worker cleanup failed (ref=%s, run=%s): %s",
                ref, run_id, describe_exception_safely(cleanup_exc),
            )
    finally:
        try:
            db.close()
        finally:
            with _ACTIVE_RUNS_LOCK:
                _ACTIVE_RUN_IDS.discard(run_id)


@router.post("/sources/{source_id}/index", status_code=202, summary="Queue indexing of active content for a source version")
def create_index_run(
    source_id: int,
    req: IndexRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """
    Queue asynchronous bounded-batch indexing for a source into pgvector.
    - Returns HTTP 202 immediately with the IndexRun record (status='running').
    - Frontend polls GET /index-runs/{id} or GET /sources/{id}/index-runs for progress.
    - Only content with status='active' is chunked and embedded.
    - Re-indexing creates a new index run (older runs are preserved for comparison).
    - Fails fast if the embedding model dimension does not match the database column.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    if req.version is not None:
        target_version = req.version
    else:
        latest_ver = (
            db.query(func.max(SourceVersion.version_no))
            .filter(SourceVersion.source_id == source_id)
            .scalar()
        )
        target_version = latest_ver if latest_ver is not None else 1

    c_size = req.chunk_size if req.chunk_size is not None else config.CHUNK_SIZE
    c_overlap = req.chunk_overlap if req.chunk_overlap is not None else config.CHUNK_OVERLAP
    c_strategy = req.chunk_strategy or "paragraph"
    eff_chunker_ver = req.chunker_version or getattr(config, "CHUNKER_VERSION", "chunker-v2-tok")

    if req.version is None:
        prev_completed = (
            db.query(IndexRun)
            .filter(
                IndexRun.source_id == source_id,
                IndexRun.source_version == target_version,
                IndexRun.status == "completed",
            )
            .order_by(IndexRun.id.desc())
            .first()
        )
        params_changed = bool(
            prev_completed
            and (
                getattr(prev_completed, "chunker_version", "chunker-v1") != eff_chunker_ver
                or prev_completed.chunk_size != c_size
                or prev_completed.chunk_overlap != c_overlap
            )
        )
        if req.rechunk or params_changed:
            target_version = create_rechunk_source_version(
                db,
                source_id=source_id,
                base_version=target_version,
                note=f"rechunk:{eff_chunker_ver}",
            )

    config.validate_embed_dim(config.EMBED_DIM_COLUMN)
    reap_stale_index_runs(db, source_id)

    # Idempotency guard: if a run for this source/version is already running, return it
    # unless it was orphaned by a prior server restart.
    existing_running = (
        db.query(IndexRun)
        .filter(
            IndexRun.source_id == source_id,
            IndexRun.tenant_id == tenant_id,
            IndexRun.source_version == target_version,
            IndexRun.status == "running",
        )
        .order_by(IndexRun.id.desc())
        .first()
    )
    if existing_running and not _reap_if_orphaned_by_restart(db, existing_running):
        return _serialize_run(existing_running)

    run = IndexRun(
        tenant_id=tenant_id,
        source_id=source_id,
        source_version=target_version,
        embed_model=config.EMBED_MODEL,
        embed_dim=config.EMBED_DIM_COLUMN,
        chunk_size=c_size,
        chunk_overlap=c_overlap,
        chunk_count=0,
        chunker_version=eff_chunker_ver,
        status="running",
        error=None,
    )
    db.add(run)
    try:
        db.commit()
        db.refresh(run)
    except Exception:
        db.rollback()
        raise

    with _ACTIVE_RUNS_LOCK:
        _ACTIVE_RUN_IDS.add(run.id)
    try:
        _INDEX_EXECUTOR.submit(
            _run_indexing_background,
            run.id,
            tenant_id,
            source_id,
            target_version,
            c_size,
            c_overlap,
            c_strategy,
            eff_chunker_ver,
        )
    except Exception:
        with _ACTIVE_RUNS_LOCK:
            _ACTIVE_RUN_IDS.discard(run.id)
        _transition_run(
            db,
            run.id,
            status="failed",
            error="Failed to enqueue indexing job.",
            finished_at=datetime.utcnow(),
        )
        db.commit()
        raise
    return _serialize_run(run)


@router.get("/index-runs", summary="List workspace index runs (optionally filtered by status)")
def list_workspace_index_runs(
    status: Optional[str] = Query(None),
    limit: int = Query(25, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return recent index runs for the active workspace, including source names."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    q = (
        db.query(IndexRun, Source.name)
        .outerjoin(Source, Source.id == IndexRun.source_id)
        .filter(IndexRun.tenant_id == tenant_id)
    )
    if status:
        q = q.filter(IndexRun.status == status.strip().lower())
    rows = q.order_by(IndexRun.id.desc()).limit(limit).all()

    out = []
    for run, source_name in rows:
        if run.status == "running":
            _reap_if_orphaned_by_restart(db, run)
            if status and run.status != status.strip().lower():
                continue
        payload = _serialize_run(run)
        payload["source_name"] = source_name or f"Source #{run.source_id}"
        out.append(payload)
    return out


@router.get("/index-runs/{index_run_id}", summary="Get status and progress for an index run")
def get_index_run(
    index_run_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return status, progress (chunk_count), and any sanitized error for an index run."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    run = db.query(IndexRun).filter(IndexRun.id == index_run_id, IndexRun.tenant_id == tenant_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Index run {index_run_id} not found.")
    _reap_if_orphaned_by_restart(db, run)
    return _serialize_run(run)


@router.get("/sources/{source_id}/index-runs", summary="List all index runs for a source")
def list_index_runs(
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return all index runs for a source ordered by most recent first."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    runs = (
        db.query(IndexRun)
        .filter(IndexRun.source_id == source_id)
        .order_by(IndexRun.id.desc())
        .all()
    )

    return [
        {
            "id": r.id,
            "source_id": r.source_id,
            "source_version": r.source_version,
            "embed_model": r.embed_model,
            "embed_dim": r.embed_dim,
            "chunk_size": r.chunk_size,
            "chunk_overlap": r.chunk_overlap,
            "chunk_count": r.chunk_count,
            "status": r.status,
            "error": r.error,
            "created_at": str(r.created_at),
            "finished_at": str(r.finished_at) if r.finished_at else None,
        }
        for r in runs
    ]


@router.get("/index-runs/{index_run_id}/chunks", summary="Preview chunks for an index run")
def get_index_run_chunks(
    index_run_id: int,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Return content preview and metadata for chunks of an index run.
    Embedding vectors are intentionally excluded from responses.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    run = db.query(IndexRun).filter(IndexRun.id == index_run_id, IndexRun.tenant_id == tenant_id).first()
    if not run:
        raise HTTPException(status_code=404, detail=f"Index run {index_run_id} not found.")

    chunks = (
        db.query(Chunk)
        .filter(Chunk.index_run_id == index_run_id)
        .order_by(Chunk.chunk_index.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    total = db.query(func.count(Chunk.id)).filter(Chunk.index_run_id == index_run_id).scalar()

    return {
        "index_run_id": index_run_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "chunks": [
            {
                "id": c.id,
                "index_run_id": c.index_run_id,
                "source_id": c.source_id,
                "document_id": c.document_id,
                "record_id": c.record_id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "content_hash": c.content_hash,
                "token_estimate": c.token_estimate,
                "metadata": c.metadata_,
            }
            for c in chunks
        ],
    }
