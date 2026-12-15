"""
retrieval/dense.py — Plain dense cosine similarity retrieval using pgvector.

Retrieves top-k chunks for a query from active index runs using cosine distance.
Falls back to numpy cosine calculation when running tests on SQLite.
"""

from typing import List, Dict, Any, Optional, Tuple, Set
import numpy as np
from sqlalchemy.orm import Session
from sqlalchemy import text, func

from db import Chunk, IndexRun, owned_index_run_ids, tenant_sql_predicate
from indexing.embedder import Embedder, get_embedder


def resolve_index_run_ids(
    db: Session,
    source_ids: List[int],
    index_run_id: Optional[int] = None,
) -> List[int]:
    """
    Resolve which index runs to retrieve chunks from.
    If index_run_id is explicitly specified, uses that single run.
    Otherwise, selects the latest completed index run for each source in source_ids.
    """
    if index_run_id is not None:
        run = db.query(IndexRun).filter(IndexRun.id == index_run_id).first()
        if not run:
            return []
        return [run.id]

    if not source_ids:
        return []

    # Batch query: get max id per source_id in one single query
    subq = (
        db.query(IndexRun.source_id, func.max(IndexRun.id).label("max_id"))
        .filter(IndexRun.source_id.in_(source_ids), IndexRun.status == "completed")
        .group_by(IndexRun.source_id)
        .all()
    )
    return [row.max_id for row in subq]


def retrieve_dense(
    db: Session,
    question: str,
    source_ids: List[int],
    index_run_id: Optional[int] = None,
    top_k: int = 5,
    embedder: Optional[Embedder] = None,
    allowed_chunk_ids: Optional[Set[int]] = None,
    index_run_ids: Optional[List[int]] = None,
) -> Tuple[List[Dict[str, Any]], List[int], List[float]]:
    """
    Execute dense vector cosine similarity search against chunks.

    Returns:
        (retrieved_chunks, resolved_index_run_ids, query_embedding)
        Each retrieved chunk contains:
          - chunk_id: int
          - rank: int (1-based)
          - score: float (1.0 - cosine_distance)
          - content: str
          - metadata: dict
          - source_id: int
          - document_id: int | None
          - record_id: int | None
          - index_run_id: int
    """
    if not source_ids and index_run_id is None and not index_run_ids:
        return [], [], []

    # If allowed_chunk_ids was explicitly filtered to empty, no chunks can match
    if allowed_chunk_ids is not None and len(allowed_chunk_ids) == 0:
        return [], [], []

    # 1. Resolve index runs to search within
    if index_run_ids:
        run_ids = list(index_run_ids)
    else:
        run_ids = resolve_index_run_ids(db, source_ids=source_ids, index_run_id=index_run_id)
    # Caller-supplied run ids are never trusted: keep only runs owned by the
    # session's tenant (fails closed on PostgreSQL when no tenant is bound).
    run_ids = owned_index_run_ids(db, run_ids)
    if not run_ids:
        return [], [], []

    # 2. Embed the query
    embedder = embedder or get_embedder()
    query_vec = embedder.embed_query(question)

    bind_engine = db.get_bind()
    is_postgres = (bind_engine.dialect.name == "postgresql")

    results = []

    if is_postgres:
        # Tune HNSW parameters for filtered scan quality
        try:
            db.execute(text("SET LOCAL hnsw.ef_search = 200;"))
        except Exception:
            pass
        try:
            db.execute(text("SET LOCAL hnsw.iterative_scan = 'relaxed_order';"))
        except Exception:
            pass

        # Format vector as string literal for pgvector: '[0.1,0.2,...]'
        vec_literal = "[" + ",".join(str(x) for x in query_vec) + "]"

        # Build query with optional allowed_chunk_ids filter
        tenant_sql, tenant_params = tenant_sql_predicate(db)
        where_clauses = ["index_run_id = ANY(:run_ids)" + tenant_sql]
        params = {
            "vec_literal": vec_literal,
            "run_ids": run_ids,
            "top_k": top_k,
            **tenant_params,
        }

        if allowed_chunk_ids is not None:
            where_clauses.append("id = ANY(:allowed_ids)")
            params["allowed_ids"] = list(allowed_chunk_ids)

        where_sql = " AND ".join(where_clauses)
        sql = text(f"""
            SELECT 
                id, index_run_id, source_id, document_id, record_id,
                chunk_index, content, metadata,
                source_version, section_id, heading_path, origin, origin_confidence, chunker_version,
                1.0 - (embedding <=> CAST(:vec_literal AS vector)) AS score
            FROM chunks
            WHERE {where_sql}
            ORDER BY embedding <=> CAST(:vec_literal AS vector) ASC
            LIMIT :top_k;
        """)

        rows = db.execute(sql, params).fetchall()

        for rank, r in enumerate(rows, start=1):
            meta = r.metadata if isinstance(r.metadata, dict) else {}
            results.append({
                "chunk_id": r.id,
                "rank": rank,
                "score": round(float(r.score), 4),
                "content": r.content,
                "metadata": meta,
                "source_id": r.source_id,
                "document_id": r.document_id,
                "record_id": r.record_id,
                "index_run_id": r.index_run_id,
                "source_version": getattr(r, "source_version", meta.get("source_version", 1)),
                "section_id": getattr(r, "section_id", meta.get("section_id")),
                "heading_path": getattr(r, "heading_path", meta.get("heading_path")),
                "origin": getattr(r, "origin", meta.get("origin")),
                "origin_confidence": getattr(r, "origin_confidence", meta.get("origin_confidence")),
                "chunker_version": getattr(r, "chunker_version", meta.get("chunker_version")),
            })
    else:
        # SQLite / in-memory fallback for testing
        all_chunks = (
            db.query(Chunk)
            .filter(Chunk.index_run_id.in_(run_ids))
            .all()
        )
        scored = []
        q_norm = np.linalg.norm(query_vec)

        for ch in all_chunks:
            if ch.embedding is None:
                continue
            if allowed_chunk_ids is not None and ch.id not in allowed_chunk_ids:
                continue
            emb = np.array(ch.embedding, dtype=np.float32)
            c_norm = np.linalg.norm(emb)
            if q_norm > 0 and c_norm > 0:
                sim = float(np.dot(query_vec, emb) / (q_norm * c_norm))
            else:
                sim = 0.0
            scored.append((sim, ch))

        # Sort descending by similarity, tie-breaking by chunk id
        scored.sort(key=lambda x: (-x[0], x[1].id))
        top_matches = scored[:top_k]

        for rank, (score, ch) in enumerate(top_matches, start=1):
            meta = ch.metadata_ if isinstance(ch.metadata_, dict) else {}
            results.append({
                "chunk_id": ch.id,
                "rank": rank,
                "score": round(score, 4),
                "content": ch.content,
                "metadata": meta,
                "source_id": ch.source_id,
                "document_id": ch.document_id,
                "record_id": ch.record_id,
                "index_run_id": ch.index_run_id,
                "source_version": getattr(ch, "source_version", meta.get("source_version", 1)),
                "section_id": getattr(ch, "section_id", meta.get("section_id")),
                "heading_path": getattr(ch, "heading_path", meta.get("heading_path")),
                "origin": getattr(ch, "origin", meta.get("origin")),
                "origin_confidence": getattr(ch, "origin_confidence", meta.get("origin_confidence")),
                "chunker_version": getattr(ch, "chunker_version", meta.get("chunker_version")),
            })

    return results, run_ids, query_vec
