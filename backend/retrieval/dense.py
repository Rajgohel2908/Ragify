"""
retrieval/dense.py — Plain dense cosine similarity retrieval using pgvector.

Retrieves top-k chunks for a query from active index runs using cosine distance.
Falls back to numpy cosine calculation when running tests on SQLite.
"""

from typing import List, Dict, Any, Optional, Tuple, Set
import numpy as np
from sqlalchemy.orm import Session
from sqlalchemy import text, func

from db import Chunk, ChunkEmbedding, IndexRun, Source, owned_index_run_ids, tenant_sql_predicate
from indexing.injection_detector import is_chunk_quarantined
from indexing.embedder import Embedder, FakeEmbedder, get_embedder
from retrieval.infra import InfraConfig, infer_embedder_spec, resolve_infra_config


def resolve_index_run_ids(
    db: Session,
    source_ids: List[int],
    index_run_id: Optional[int] = None,
    embed_model: Optional[str] = None,
) -> List[int]:
    """
    Resolve which index runs to retrieve chunks from.
    If index_run_id is explicitly specified, uses that single run.
    Otherwise, selects the latest active completed index run for each source in source_ids.
    If embed_model is provided and runs exist specifically for that model, prefers them.
    """
    if index_run_id is not None:
        run = db.query(IndexRun).filter(IndexRun.id == index_run_id).first()
        if not run:
            return []
        return [run.id]

    if not source_ids:
        return []

    if embed_model:
        model_subq = (
            db.query(IndexRun.source_id, func.max(IndexRun.id).label("max_id"))
            .filter(
                IndexRun.source_id.in_(source_ids),
                IndexRun.status == "completed",
                IndexRun.embed_model == embed_model,
            )
            .group_by(IndexRun.source_id)
            .all()
        )
        by_src = {row.source_id: row.max_id for row in model_subq}
        missing = [sid for sid in source_ids if sid not in by_src]
        if missing:
            fallback_subq = (
                db.query(IndexRun.source_id, func.max(IndexRun.id).label("max_id"))
                .filter(IndexRun.source_id.in_(missing), IndexRun.status == "completed")
                .group_by(IndexRun.source_id)
                .all()
            )
            for row in fallback_subq:
                by_src[row.source_id] = row.max_id
        return list(by_src.values())

    # Batch query: get max id per source_id in one single query
    subq = (
        db.query(IndexRun.source_id, func.max(IndexRun.id).label("max_id"))
        .filter(IndexRun.source_id.in_(source_ids), IndexRun.status == "completed")
        .group_by(IndexRun.source_id)
        .all()
    )
    return [row.max_id for row in subq]


def _apply_pg_hnsw_settings(db: Session, infra_cfg: InfraConfig) -> Dict[str, Any]:
    """
    Configure session-local HNSW scan settings safely on PostgreSQL.
    Note: pgvector registers hnsw.* GUCs when the vector shared library loads in the
    backend session, so we touch a vector expression inside a savepoint first.
    """
    ef = max(10, min(1000, int(getattr(infra_cfg, "hnsw_ef_search", 200) or 200)))
    mode = str(getattr(infra_cfg, "iterative_scan", "relaxed_order") or "relaxed_order").strip().lower()
    if mode not in ("off", "relaxed_order", "strict_order"):
        mode = "relaxed_order"
    info = {"ef_search": ef, "iterative_scan": mode, "applied": False}
    try:
        with db.begin_nested():
            # Ensure pgvector shared library is loaded in this backend so hnsw.* GUCs exist
            db.execute(text("SELECT CAST('[0]' AS vector) <=> CAST('[0]' AS vector)"))
            db.execute(text(f"SET LOCAL hnsw.ef_search = {ef};"))
            db.execute(text(f"SET LOCAL hnsw.iterative_scan = '{mode}';"))
            info["applied"] = True
    except Exception:
        # Older pgvector (<0.8.0) may lack hnsw.iterative_scan: still apply ef_search cleanly
        try:
            with db.begin_nested():
                db.execute(text("SELECT CAST('[0]' AS vector) <=> CAST('[0]' AS vector)"))
                db.execute(text(f"SET LOCAL hnsw.ef_search = {ef};"))
                info["iterative_scan"] = "unsupported"
                info["applied"] = True
        except Exception:
            pass
    return info


def retrieve_dense(
    db: Session,
    question: str,
    source_ids: List[int],
    index_run_id: Optional[int] = None,
    top_k: int = 5,
    embedder: Optional[Embedder] = None,
    allowed_chunk_ids: Optional[Set[int]] = None,
    index_run_ids: Optional[List[int]] = None,
    infra_config: Optional[InfraConfig] = None,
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

    eff_infra = infra_config or resolve_infra_config()

    # 1. Resolve index runs to search within
    if index_run_ids:
        run_ids = list(index_run_ids)
    else:
        run_ids = resolve_index_run_ids(
            db,
            source_ids=source_ids,
            index_run_id=index_run_id,
            embed_model=eff_infra.embed_model,
        )
    # Caller-supplied run ids are never trusted: keep only runs owned by the
    # session's tenant (fails closed on PostgreSQL when no tenant is bound).
    run_ids = owned_index_run_ids(db, run_ids)
    if not run_ids:
        return [], [], []

    # Honor atomically switched Source.active_embed_model when InfraConfig didn't pin another model
    if infra_config is None or (
        eff_infra.embed_model == getattr(get_embedder(), "model_name", None)
        and source_ids
    ):
        try:
            active_models = {
                r[0]
                for r in db.query(Source.active_embed_model)
                .filter(Source.id.in_(source_ids), Source.active_embed_model.isnot(None))
                .all()
                if r and r[0]
            }
            if len(active_models) == 1:
                switched = next(iter(active_models))
                if switched != eff_infra.embed_model:
                    sw_spec = infer_embedder_spec(switched)
                    eff_infra = InfraConfig(
                        iterative_scan=eff_infra.iterative_scan,
                        hnsw_ef_search=eff_infra.hnsw_ef_search,
                        lexical_backend=eff_infra.lexical_backend,
                        embed_model=switched,
                        embed_dim=int(sw_spec["dim"]),
                        embed_max_tokens=int(sw_spec["max_tokens"]),
                        query_prefix=str(sw_spec["query_prefix"]),
                        passage_prefix=str(sw_spec["passage_prefix"]),
                        version=eff_infra.version,
                    )
        except Exception:
            pass

    # 2. Embed the query using configured embedder & prefixes
    if embedder is None:
        if eff_infra.embed_model and (
            eff_infra.embed_model != getattr(get_embedder(), "model_name", None)
            or eff_infra.query_prefix
        ):
            embedder = get_embedder(
                model_name=eff_infra.embed_model,
                query_prefix=eff_infra.query_prefix,
                passage_prefix=eff_infra.passage_prefix,
                max_tokens=eff_infra.embed_max_tokens,
                strict_dim_check=False,
            )
        else:
            embedder = get_embedder()
    query_vec = embedder.embed_query(question)
    q_dim = len(query_vec)

    # Check if dedicated model-isolated chunk_embeddings rows exist for (run_ids, embed_model)
    target_model = getattr(embedder, "model_name", None) or eff_infra.embed_model
    if isinstance(embedder, FakeEmbedder) and target_model == "fake-embedder":
        target_model = eff_infra.embed_model

    ce_run_ids: Set[int] = set()
    try:
        ce_rows = (
            db.query(ChunkEmbedding.index_run_id)
            .filter(
                ChunkEmbedding.index_run_id.in_(run_ids),
                ChunkEmbedding.embed_model == target_model,
                ChunkEmbedding.embed_dim == q_dim,
            )
            .distinct()
            .all()
        )
        ce_run_ids = {int(r[0]) for r in ce_rows if r and r[0] is not None}
    except Exception:
        ce_run_ids = set()

    # For runs NOT in chunk_embeddings, only search chunks.embedding when model & dim match
    matching_legacy_runs: List[int] = []
    if len(ce_run_ids) < len(run_ids):
        rem_runs = [rid for rid in run_ids if rid not in ce_run_ids]
        run_objs = db.query(IndexRun).filter(IndexRun.id.in_(rem_runs)).all()
        for r in run_objs:
            if (r.embed_model == target_model and int(r.embed_dim) == q_dim) or (
                isinstance(embedder, FakeEmbedder) and int(r.embed_dim) == q_dim
            ):
                matching_legacy_runs.append(r.id)

    bind_engine = db.get_bind()
    is_postgres = (bind_engine.dialect.name == "postgresql")

    results = []

    if is_postgres:
        # Configure HNSW parameters safely inside a savepoint
        _apply_pg_hnsw_settings(db, eff_infra)

        vec_literal = "[" + ",".join(str(x) for x in query_vec) + "]"
        tenant_sql, tenant_params = tenant_sql_predicate(db)

        raw_rows = []
        if ce_run_ids:
            ce_clauses = [
                "ce.index_run_id = ANY(:ce_run_ids)",
                "ce.embed_model = :embed_model",
                "ce.embed_dim = :embed_dim",
                "c.quarantined = FALSE",
                "COALESCE(c.origin_flag, 'clean') <> 'injection_suspect'",
            ]
            if tenant_sql:
                ce_clauses.append("c.tenant_id = :tenant_id")
            ce_params: Dict[str, Any] = {
                "vec_literal": vec_literal,
                "ce_run_ids": list(ce_run_ids),
                "embed_model": target_model,
                "embed_dim": q_dim,
                "top_k": top_k,
                **tenant_params,
            }
            if allowed_chunk_ids is not None:
                ce_clauses.append("c.id = ANY(:allowed_ids)")
                ce_params["allowed_ids"] = list(allowed_chunk_ids)
            ce_where = " AND ".join(ce_clauses)
            ce_sql = text(f"""
                SELECT
                    c.id, c.index_run_id, c.source_id, c.document_id, c.record_id,
                    c.chunk_index, c.content, c.metadata,
                    c.source_version, c.section_id, c.heading_path, c.origin, c.origin_confidence, c.chunker_version,
                    1.0 - ((ce.embedding::vector({q_dim})) <=> CAST(:vec_literal AS vector({q_dim}))) AS score
                FROM chunk_embeddings ce
                JOIN chunks c ON c.id = ce.chunk_id
                WHERE {ce_where}
                ORDER BY (ce.embedding::vector({q_dim})) <=> CAST(:vec_literal AS vector({q_dim})) ASC
                LIMIT :top_k;
            """)
            raw_rows.extend(db.execute(ce_sql, ce_params).fetchall())

        if matching_legacy_runs:
            where_clauses = [
                "index_run_id = ANY(:run_ids)" + tenant_sql,
                "quarantined = FALSE",
                "COALESCE(origin_flag, 'clean') <> 'injection_suspect'",
            ]
            params: Dict[str, Any] = {
                "vec_literal": vec_literal,
                "run_ids": matching_legacy_runs,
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
            raw_rows.extend(db.execute(sql, params).fetchall())

        # Deduplicate & merge across ce_run_ids + legacy_runs if mixed across sources
        seen_cids: Set[int] = set()
        merged_rows = []
        for r in raw_rows:
            if r.id not in seen_cids:
                seen_cids.add(r.id)
                merged_rows.append(r)
        merged_rows.sort(key=lambda r: (-float(r.score), int(r.id)))

        for rank, r in enumerate(merged_rows[:top_k], start=1):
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
        scored = []
        q_norm = np.linalg.norm(query_vec)

        if ce_run_ids:
            ce_pairs = (
                db.query(ChunkEmbedding, Chunk)
                .join(Chunk, Chunk.id == ChunkEmbedding.chunk_id)
                .filter(
                    ChunkEmbedding.index_run_id.in_(list(ce_run_ids)),
                    ChunkEmbedding.embed_model == target_model,
                    ChunkEmbedding.embed_dim == q_dim,
                )
                .all()
            )
            for ce, ch in ce_pairs:
                if ce.embedding is None or is_chunk_quarantined(ch):
                    continue
                if allowed_chunk_ids is not None and ch.id not in allowed_chunk_ids:
                    continue
                emb = np.array(ce.embedding, dtype=np.float32)
                c_norm = np.linalg.norm(emb)
                sim = float(np.dot(query_vec, emb) / (q_norm * c_norm)) if (q_norm > 0 and c_norm > 0) else 0.0
                scored.append((sim, ch))

        if matching_legacy_runs:
            all_chunks = (
                db.query(Chunk)
                .filter(Chunk.index_run_id.in_(matching_legacy_runs))
                .all()
            )
            for ch in all_chunks:
                if ch.embedding is None or is_chunk_quarantined(ch):
                    continue
                if allowed_chunk_ids is not None and ch.id not in allowed_chunk_ids:
                    continue
                emb = np.array(ch.embedding, dtype=np.float32)
                if len(emb) != q_dim:
                    continue
                c_norm = np.linalg.norm(emb)
                sim = float(np.dot(query_vec, emb) / (q_norm * c_norm)) if (q_norm > 0 and c_norm > 0) else 0.0
                scored.append((sim, ch))

        # Sort descending by similarity, tie-breaking by chunk id
        scored.sort(key=lambda x: (-x[0], x[1].id))
        seen_ids: Set[int] = set()
        deduped = []
        for sim, ch in scored:
            if ch.id not in seen_ids:
                seen_ids.add(ch.id)
                deduped.append((sim, ch))
        top_matches = deduped[:top_k]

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
