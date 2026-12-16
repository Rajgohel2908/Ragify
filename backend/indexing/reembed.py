"""
indexing/reembed.py — Multi-model embedding migration, atomic switch, and rollback (Phase H7).

Ensures vectors from different embedding models or dimensions are NEVER mixed in one
HNSW index: stores model-specific vectors in `chunk_embeddings`, builds a per-(model, dim)
partial HNSW index on PostgreSQL, atomically switches `sources.active_embed_model`, and
supports one-step rollback while invalidating affected semantic cache entries.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

import config
from db import Chunk, ChunkEmbedding, IndexRun, Source
from generation.cache import invalidate_semantic_cache
from indexing.chunker import _build_contextual_header
from indexing.embedder import Embedder, get_embedder
from retrieval.infra import infer_embedder_spec

logger = logging.getLogger(__name__)


def _partial_hnsw_index_name(embed_model: str, embed_dim: int) -> str:
    slug = hashlib.sha1(f"{embed_model}:{embed_dim}".encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
    return f"ix_ce_hnsw_{slug}_{int(embed_dim)}"


def ensure_model_hnsw_index(db: Session, embed_model: str, embed_dim: int) -> Optional[str]:
    """
    Create a partial HNSW index isolated strictly to `(embed_model, embed_dim)` on PostgreSQL.
    Vectors from different models or dimensions never share an index.
    """
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return None
    dim = int(embed_dim)
    if dim <= 0 or dim > 4096:
        raise ValueError(f"Unsupported embedding dimension for HNSW partial index: {dim}")
    if "\x00" in embed_model:
        raise ValueError("Invalid embed_model string")

    idx_name = _partial_hnsw_index_name(embed_model, dim)
    escaped_model = embed_model.replace("'", "''")
    ddl = (
        f"CREATE INDEX IF NOT EXISTS {idx_name} "
        f"ON chunk_embeddings USING hnsw ((embedding::vector({dim})) vector_cosine_ops) "
        f"WHERE embed_model = '{escaped_model}' AND embed_dim = {dim};"
    )
    with db.begin_nested():
        db.execute(text(ddl))
    return idx_name


def reembed_source_for_model(
    db: Session,
    source_id: int,
    embed_model: str,
    *,
    tenant_id: Optional[int] = None,
    embedder: Optional[Embedder] = None,
    batch_size: int = 32,
    activate: bool = True,
    max_tokens: Optional[int] = None,
    query_prefix: Optional[str] = None,
    passage_prefix: Optional[str] = None,
    index_run_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """
    Re-embed existing completed chunks of `source_id` using `embed_model` into model-isolated
    `chunk_embeddings` storage, build its dedicated partial HNSW index, and optionally switch
    `Source.active_embed_model` atomically (storing `previous_embed_model` for rollback).
    """
    source = db.query(Source).filter(Source.id == source_id).first()
    if source is None:
        raise ValueError(f"Source {source_id} not found.")

    eff_tenant_id = int(tenant_id or getattr(source, "tenant_id", 1) or 1)
    if index_run_ids:
        runs = db.query(IndexRun).filter(IndexRun.id.in_(index_run_ids)).all()
    else:
        latest = (
            db.query(IndexRun)
            .filter(IndexRun.source_id == source_id, IndexRun.status == "completed")
            .order_by(IndexRun.id.desc())
            .first()
        )
        runs = [latest] if latest else []

    if not runs:
        raise ValueError(f"No completed IndexRun found for source {source_id}.")

    run_ids = [r.id for r in runs]
    chunks = (
        db.query(Chunk)
        .filter(Chunk.index_run_id.in_(run_ids))
        .order_by(Chunk.id.asc())
        .all()
    )

    spec = infer_embedder_spec(embed_model)
    eff_embedder = embedder or get_embedder(
        model_name=embed_model,
        query_prefix=spec["query_prefix"] if query_prefix is None else query_prefix,
        passage_prefix=spec["passage_prefix"] if passage_prefix is None else passage_prefix,
        max_tokens=max_tokens or spec["max_tokens"],
        strict_dim_check=False,
    )
    dim = int(getattr(eff_embedder, "dimension", None) or spec["dim"])

    embedded_count = 0
    for i in range(0, len(chunks), max(1, batch_size)):
        batch = chunks[i : i + max(1, batch_size)]
        texts: List[str] = []
        for ch in batch:
            meta = ch.metadata_ if isinstance(ch.metadata_, dict) else {}
            hdr = _build_contextual_header(
                meta.get("title"),
                getattr(ch, "heading_path", None) or meta.get("heading_path"),
            )
            texts.append(f"{hdr}{ch.content}" if hdr else ch.content)
        vectors = eff_embedder.embed_documents(texts)
        for ch, vec in zip(batch, vectors):
            existing = (
                db.query(ChunkEmbedding)
                .filter(ChunkEmbedding.chunk_id == ch.id, ChunkEmbedding.embed_model == embed_model)
                .first()
            )
            if existing is not None:
                existing.embed_dim = len(vec)
                existing.embedding = vec
                existing.index_run_id = ch.index_run_id
            else:
                db.add(
                    ChunkEmbedding(
                        tenant_id=eff_tenant_id,
                        chunk_id=ch.id,
                        index_run_id=ch.index_run_id,
                        source_id=source_id,
                        embed_model=embed_model,
                        embed_dim=len(vec),
                        embedding=vec,
                    )
                )
            embedded_count += 1
        db.flush()

    idx_name = ensure_model_hnsw_index(db, embed_model=embed_model, embed_dim=dim)

    prev_model = source.active_embed_model or runs[0].embed_model or config.EMBED_MODEL
    if activate:
        if prev_model != embed_model:
            source.previous_embed_model = prev_model
        source.active_embed_model = embed_model

    db.commit()
    if activate:
        try:
            invalidate_semantic_cache(db, tenant_id=eff_tenant_id, source_id=source_id)
        except Exception:
            pass

    return {
        "source_id": source_id,
        "index_run_ids": run_ids,
        "embed_model": embed_model,
        "embed_dim": dim,
        "chunks_embedded": embedded_count,
        "activated": bool(activate),
        "previous_embed_model": source.previous_embed_model,
        "index_name": idx_name,
    }


def rollback_source_embed_model(
    db: Session,
    source_id: int,
    target_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Atomically roll back `Source.active_embed_model` to the previous or default model."""
    source = db.query(Source).filter(Source.id == source_id).first()
    if source is None:
        raise ValueError(f"Source {source_id} not found.")

    current_model = source.active_embed_model or config.EMBED_MODEL
    rollback_to = target_model or source.previous_embed_model or config.EMBED_MODEL
    source.active_embed_model = rollback_to
    source.previous_embed_model = current_model
    db.commit()

    try:
        invalidate_semantic_cache(
            db,
            tenant_id=int(getattr(source, "tenant_id", 1) or 1),
            source_id=source_id,
        )
    except Exception:
        pass

    return {
        "source_id": source_id,
        "rolled_back_from": current_model,
        "active_embed_model": rollback_to,
    }
