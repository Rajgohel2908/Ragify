"""
routers/indexing.py — Indexing management endpoints for Phase 4 baseline RAG.

POST /sources/{id}/index         — Chunk, embed, and store active source content
GET  /sources/{id}/index-runs    — List all index runs for a source
GET  /index-runs/{id}/chunks     — Preview chunks with metadata (no embeddings)
"""

from typing import Optional, List
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

import config
from db import get_db, set_tenant_context, Source, Document, Record, SourceVersion, IndexRun, Chunk, DocumentOverride, safe_json, new_error_reference, describe_exception_safely
import logging

logger = logging.getLogger(__name__)
from auth.dependencies import AuthContext, get_current_auth, require_role, require_tenant
from indexing.chunker import chunk_active_source_content
from indexing.embedder import get_embedder

router = APIRouter()


class IndexRequest(BaseModel):
    version: Optional[int] = None
    chunk_size: Optional[int] = None
    chunk_overlap: Optional[int] = None
    chunk_strategy: Optional[str] = "paragraph"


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


def perform_indexing(
    db: Session,
    source_id: int,
    version: Optional[int] = None,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    chunk_strategy: Optional[str] = "paragraph",
) -> IndexRun:
    """
    Perform indexing of active content for a source version into pgvector.
    Reusable by both the indexing router and the Phase 6B recommender apply logic.
    """
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    if version is not None:
        target_version = version
    else:
        latest_ver = (
            db.query(func.max(SourceVersion.version_no))
            .filter(SourceVersion.source_id == source_id)
            .scalar()
        )
        target_version = latest_ver if latest_ver is not None else 1

    c_size = chunk_size if chunk_size is not None else config.CHUNK_SIZE
    c_overlap = chunk_overlap if chunk_overlap is not None else config.CHUNK_OVERLAP

    embedder = get_embedder()
    config.validate_embed_dim(embedder.dimension)

    reap_stale_index_runs(db, source_id)

    # 1. Create index_runs row in 'running' status
    t_id = source.tenant_id   # verified parent source (NOT NULL)
    run = IndexRun(
        tenant_id=t_id,
        source_id=source_id,
        source_version=target_version,
        embed_model=config.EMBED_MODEL,
        embed_dim=embedder.dimension,
        chunk_size=c_size,
        chunk_overlap=c_overlap,
        chunk_count=0,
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
        # 2. Fetch only ACTIVE documents and records for the target version
        docs = (
            db.query(Document)
            .filter(
                Document.source_id == source_id,
                Document.version_no == target_version,
                Document.status == "active",
            )
            .all()
        )

        recs = (
            db.query(Record)
            .filter(
                Record.source_id == source_id,
                Record.version_no == target_version,
                Record.status == "active",
            )
            .all()
        )

        # 3. Fetch any document overrides for active documents
        doc_ids = [d.id for d in docs]
        overrides_list = (
            db.query(DocumentOverride)
            .filter(DocumentOverride.document_id.in_(doc_ids))
            .all()
            if doc_ids else []
        )
        overrides_map = {o.document_id: o for o in overrides_list}

        # 4. Chunk active content with overrides applied
        chunks_data = chunk_active_source_content(
            source_id=source_id,
            source_name=source.name,
            source_type=source.source_type,
            source_version=target_version,
            documents=docs,
            records=recs,
            chunk_size=c_size,
            chunk_overlap=c_overlap,
            overrides=overrides_map,
            chunk_strategy=chunk_strategy or "paragraph",
        )

        # 4. Embed chunks in batches of 32
        if chunks_data:
            texts = [c["content"] for c in chunks_data]
            embeddings = embedder.embed_documents(texts)

            for c_data, emb in zip(chunks_data, embeddings):
                chunk_record = Chunk(
                    tenant_id=t_id,
                    index_run_id=run.id,
                    source_id=source_id,
                    document_id=c_data["document_id"],
                    record_id=c_data["record_id"],
                    chunk_index=c_data["chunk_index"],
                    content=c_data["content"],
                    content_hash=c_data["content_hash"],
                    token_estimate=c_data["token_estimate"],
                    embedding=emb,
                    metadata_=safe_json(c_data["metadata"]),
                )
                db.add(chunk_record)

        # 5. Insert chunks and mark the run completed in ONE transaction (compare-and-set)
        if datetime.utcnow() - started > MAX_RUN_DURATION:
            raise IndexRunNoLongerActive(RUN_TOO_LONG_ERROR)
        db.flush()
        if not _transition_run(db, run_id, status="completed",
                               chunk_count=len(chunks_data), finished_at=datetime.utcnow()):
            raise IndexRunNoLongerActive(f"Index run {run_id} is no longer running.")
        db.commit()
        db.refresh(run)
        return run

    except Exception as e:
        # Never persist/return str(e): SQLAlchemy errors embed chunk text (bound parameters).
        ref = new_error_reference()
        logger.error("Indexing failed (ref=%s, source=%s): %s", ref, source_id, describe_exception_safely(e))
        try:
            db.rollback()
            # Only if still 'running': a reaped run keeps its "interrupted" error.
            if _transition_run(db, run_id, status="failed",
                               error=f"Indexing failed. Reference: {ref}",
                               finished_at=datetime.utcnow()):
                db.query(Chunk).filter(Chunk.index_run_id == run_id).delete(synchronize_session=False)
            db.commit()
        except Exception as cleanup_exc:
            # The run stays 'running'; reap_stale_index_runs() fails it on a later attempt.
            db.rollback()
            logger.error(
                "Could not mark index run %s failed (ref=%s): %s",
                run_id, ref, describe_exception_safely(cleanup_exc),
            )
        raise


@router.post("/sources/{source_id}/index", summary="Index active content for a source version")
def create_index_run(
    source_id: int,
    req: IndexRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """
    Index active documents and structured records for a source into pgvector.
    - Only content with status='active' is chunked and embedded.
    - Re-indexing creates a new index run (older runs are preserved for comparison).
    - Fails fast if the embedding model dimension does not match the database column.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")
    run = perform_indexing(
        db=db,
        source_id=source_id,
        version=req.version,
        chunk_size=req.chunk_size,
        chunk_overlap=req.chunk_overlap,
        chunk_strategy=req.chunk_strategy or "paragraph",
    )
    return {
        "id": run.id,
        "source_id": run.source_id,
        "source_version": run.source_version,
        "embed_model": run.embed_model,
        "embed_dim": run.embed_dim,
        "chunk_size": run.chunk_size,
        "chunk_overlap": run.chunk_overlap,
        "chunk_count": run.chunk_count,
        "status": run.status,
        "error": run.error,
        "created_at": str(run.created_at),
        "finished_at": str(run.finished_at) if run.finished_at else None,
    }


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
