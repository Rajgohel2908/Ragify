"""
routers/sources.py — Source listing and quality reporting endpoints.

GET /sources                       — list all sources with document/record counts
GET /sources/{source_id}/documents — list documents (no content field)
GET /sources/{source_id}/quality   — aggregate quality report
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from db import (
    get_db,
    set_tenant_context,
    Source,
    Document,
    Record,
    IndexRun,
    Chunk,
    SpaceSource,
    CleaningProposal,
    TransformLog,
    QualityReport,
    FileRecord,
    SourceVersion,
    safe_json,
)
from auth.dependencies import get_current_auth, require_role, AuthContext, require_tenant
from profiler.text_quality import (
    check_exact_duplicate,
    check_near_duplicate,
    check_freshness,
)
from datetime import datetime, timezone

router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# GET /sources
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/sources", summary="List all sources with document and record counts")
def list_sources(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Return all sources for the active tenant/workspace, each with a count of associated documents and records.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)

    from db import SpaceSource
    space_source_ids = {r[0] for r in db.query(SpaceSource.source_id).filter(SpaceSource.tenant_id == tenant_id).all()}

    query = db.query(Source)
    if tenant_id != 1:
        query = query.filter((Source.tenant_id == tenant_id) | (Source.id.in_(space_source_ids)))
    else:
        query = query.filter((Source.tenant_id == 1) | (Source.tenant_id.is_(None)) | (Source.id.in_(space_source_ids)))

    sources = query.order_by(Source.id.desc()).all()
    result = []

    for s in sources:
        doc_count = db.query(func.count(Document.id)).filter(
            Document.source_id == s.id
        ).scalar()
        rec_count = db.query(func.count(Record.id)).filter(
            Record.source_id == s.id
        ).scalar()

        latest_run = (
            db.query(IndexRun)
            .filter(IndexRun.source_id == s.id, IndexRun.status == "completed")
            .order_by(IndexRun.id.desc())
            .first()
        )
        is_indexed = latest_run is not None and (latest_run.chunk_count or 0) > 0
        chunks_count = latest_run.chunk_count if latest_run else 0

        result.append({
            "id":            s.id,
            "source_type":   s.source_type,
            "name":          s.name,
            "origin":        s.origin,
            "file_id":       s.file_id,
            "created_at":    str(s.created_at),
            "document_count": doc_count,
            "record_count":   rec_count,
            "is_indexed":    is_indexed,
            "chunks_count":  chunks_count,
            "index_run_id":  latest_run.id if latest_run else None,
        })

    return result


@router.get("/sources/{source_id}", summary="Get a single source with document, record, and chunk counts")
def get_source(
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return a single source belonging to the active tenant."""
    query = db.query(Source).filter(Source.id == source_id)
    if auth.tenant_id == 1:
        query = query.filter((Source.tenant_id == 1) | (Source.tenant_id.is_(None)))
    else:
        query = query.filter(Source.tenant_id == auth.tenant_id)

    s = query.first()
    if not s:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    doc_count = db.query(func.count(Document.id)).filter(Document.source_id == s.id).scalar()
    rec_count = db.query(func.count(Record.id)).filter(Record.source_id == s.id).scalar()
    latest_run = (
        db.query(IndexRun)
        .filter(IndexRun.source_id == s.id, IndexRun.status == "completed")
        .order_by(IndexRun.id.desc())
        .first()
    )
    is_indexed = latest_run is not None and (latest_run.chunk_count or 0) > 0
    chunks_count = latest_run.chunk_count if latest_run else 0

    return {
        "id": s.id,
        "tenant_id": s.tenant_id,
        "source_type": s.source_type,
        "name": s.name,
        "origin": s.origin,
        "file_id": s.file_id,
        "created_at": str(s.created_at),
        "document_count": doc_count,
        "record_count": rec_count,
        "is_indexed": is_indexed,
        "chunks_count": chunks_count,
        "index_run_id": latest_run.id if latest_run else None,
    }


def _safe_index_error(exc: Exception) -> str:
    """Client-facing indexing error: intentional HTTP messages pass through; anything
    else becomes a generic message with a reference id (never raw DB/document text)."""
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    import logging
    from db import describe_exception_safely, new_error_reference
    ref = new_error_reference()
    logging.getLogger(__name__).error("Batch indexing failed (ref=%s): %s", ref, describe_exception_safely(exc))
    return f"Indexing failed. Reference: {ref}"


@router.post("/sources/index-unindexed", summary="Index all sources that have not been indexed yet")
def index_unindexed_sources(
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """
    Finds all sources for the current tenant that do not have a completed IndexRun,
    and runs perform_indexing on them.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)

    from db import SpaceSource
    space_source_ids = {r[0] for r in db.query(SpaceSource.source_id).filter(SpaceSource.tenant_id == tenant_id).all()}

    query = db.query(Source)
    if tenant_id != 1:
        query = query.filter((Source.tenant_id == tenant_id) | (Source.id.in_(space_source_ids)))
    else:
        query = query.filter((Source.tenant_id == 1) | (Source.tenant_id.is_(None)) | (Source.id.in_(space_source_ids)))

    # Plain values: ORM instances expire on rollback, and refreshing a source that
    # was deleted meanwhile would raise outside the per-source error handling.
    targets = [(s.id, s.name) for s in query.all()]
    indexed_sources = []
    errors = []
    already_indexed = 0

    from routers.indexing import perform_indexing
    set_tenant_context(db, tenant_id)

    for source_id, source_name in targets:
        try:
            completed_run = db.query(IndexRun).filter(
                IndexRun.source_id == source_id,
                IndexRun.status == "completed",
                IndexRun.chunk_count > 0,
            ).first()
            if completed_run:
                already_indexed += 1
                continue

            run = perform_indexing(db, source_id=source_id, version=None)
            indexed_sources.append({
                "source_id": source_id,
                "name": source_name,
                "chunks_count": run.chunk_count,
                "status": run.status,
            })
        except Exception as e:
            # A failed flush/statement leaves the transaction unusable; roll back so the
            # next source starts clean (after_begin re-applies the tenant context).
            db.rollback()
            errors.append({
                "source_id": source_id,
                "name": source_name,
                "error": _safe_index_error(e),
            })

    return {
        "indexed_count": len(indexed_sources),
        "failed_count": len(errors),
        "already_indexed_count": already_indexed,
        "indexed_sources": indexed_sources,
        "errors": errors,
    }


# ─────────────────────────────────────────────────────────────────────────────
# GET /sources/{source_id}/documents
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/sources/{source_id}/documents",
    summary="List documents for a source (no content body)",
)
def list_documents(
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Return document metadata for a source.
    The full content field is omitted — use GET /documents/{id} for that.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    docs = (
        db.query(Document)
        .filter(Document.source_id == source_id)
        .order_by(Document.id)
        .all()
    )

    return [
        {
            "id":           d.id,
            "modality":     d.modality,
            "title":        d.title,
            "url":          d.url,
            "page_number":  d.page_number,
            "word_count":   d.word_count,
            "content_hash": d.content_hash,
            "published_at": str(d.published_at) if d.published_at else None,
            "fetched_at":   str(d.fetched_at),
            # Quality flags only — no matches/snippets in the list view
            "quality_flags": _summarise_quality(d.quality),
        }
        for d in docs
    ]


# ─────────────────────────────────────────────────────────────────────────────
# GET /sources/{source_id}/quality
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/sources/{source_id}/quality",
    summary="Aggregate quality report for a source",
)
def source_quality(
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Compute and return an aggregate quality report for all documents in a source.

    Includes:
      - document_count, total_words
      - duplicate_groups (exact), near_duplicate_pairs
      - freshness_distribution
      - short_documents list
      - injection_suspects list
      - issues: human-readable list with severity (critical / warning / info)

    All quality signals are heuristics — labeled as such in the output.
    """
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    docs = (
        db.query(Document)
        .filter(Document.source_id == source_id)
        .order_by(Document.id)
        .all()
    )

    if not docs:
        return {
            "source_id":       source_id,
            "document_count":  0,
            "total_words":     0,
            "note":            "No documents found for this source.",
            "issues":          [],
        }

    # ── Basic stats ───────────────────────────────────────────────────────────
    document_count = len(docs)
    total_words = sum((d.word_count or 0) for d in docs)

    # ── Exact duplicate check ─────────────────────────────────────────────────
    doc_list = [
        {"id": d.id, "content": d.content or "", "content_hash": d.content_hash or ""}
        for d in docs
    ]
    exact_dup = check_exact_duplicate(doc_list)
    dup_groups = exact_dup["detail"]["duplicate_groups"]

    # ── Near-duplicate check ──────────────────────────────────────────────────
    near_dup = check_near_duplicate(doc_list)
    near_pairs = near_dup["detail"]["near_duplicate_pairs"]

    # ── Freshness distribution ────────────────────────────────────────────────
    freshness_dist = {"fresh": 0, "aging": 0, "stale": 0, "unknown": 0}
    for d in docs:
        q = d.quality or {}
        level = q.get("freshness", {}).get("flag", "unknown")
        freshness_dist[level] = freshness_dist.get(level, 0) + 1

    # ── Short documents ───────────────────────────────────────────────────────
    short_docs = [
        {"id": d.id, "title": d.title, "url": d.url, "word_count": d.word_count}
        for d in docs
        if (d.quality or {}).get("short_content", {}).get("flag")
    ]

    # ── Injection suspects ────────────────────────────────────────────────────
    injection_docs = []
    for d in docs:
        q = d.quality or {}
        inj = q.get("injection_suspect", {})
        if inj.get("flag"):
            injection_docs.append({
                "id":      d.id,
                "title":   d.title,
                "url":     d.url,
                "matches": inj.get("detail", {}).get("matches", []),
            })

    # ── Build human-readable issues list ─────────────────────────────────────
    issues = []

    if dup_groups:
        issues.append({
            "severity": "critical",
            "message":  (
                f"[Heuristic] {len(dup_groups)} exact-duplicate group(s) detected "
                f"(SHA-256 of normalised text matches)."
            ),
        })

    if near_pairs:
        issues.append({
            "severity": "warning",
            "message":  (
                f"[Heuristic] {len(near_pairs)} near-duplicate pair(s) detected "
                f"(word 5-gram Jaccard >= 0.85)."
            ),
        })

    stale_count = freshness_dist.get("stale", 0)
    if stale_count:
        issues.append({
            "severity": "warning",
            "message":  (
                f"[Heuristic] {stale_count} document(s) are stale "
                f"(published >= 730 days ago)."
            ),
        })

    if freshness_dist.get("unknown", 0) == document_count:
        issues.append({
            "severity": "info",
            "message":  "[Heuristic] No publication dates found — freshness cannot be determined.",
        })

    if short_docs:
        issues.append({
            "severity": "warning",
            "message":  f"[Heuristic] {len(short_docs)} document(s) have fewer than 30 words.",
        })

    if injection_docs:
        issues.append({
            "severity": "critical",
            "message":  (
                f"[Heuristic] {len(injection_docs)} document(s) contain possible "
                "prompt-injection patterns. Review before using as LLM context."
            ),
        })

    # ── Contradiction / numeric divergence detection across documents ──────────
    import re as _re
    contradictions = []
    if len(docs) >= 2:
        doc_sigs = []
        for d in docs[:60]:
            txt = (d.content or "")[:2000]
            words = set(w for w in _re.findall(r"[a-z]{4,}", txt.lower()))
            nums = set(_re.findall(r"\$?\b\d+(?:[.,]\d+)?%?", txt))
            if words and nums:
                doc_sigs.append((d, words, nums))
        for i in range(len(doc_sigs)):
            for j in range(i + 1, len(doc_sigs)):
                d1, w1, n1 = doc_sigs[i]
                d2, w2, n2 = doc_sigs[j]
                jac = len(w1 & w2) / max(1, len(w1 | w2))
                if jac >= 0.35 and n1 != n2 and len(n1 ^ n2) > 0:
                    contradictions.append({
                        "doc_a_id": d1.id,
                        "doc_b_id": d2.id,
                        "doc_a_title": d1.title,
                        "doc_b_title": d2.title,
                        "topic_similarity": round(jac, 2),
                        "numbers_a": sorted(n1)[:5],
                        "numbers_b": sorted(n2)[:5],
                    })
                    if len(contradictions) >= 10:
                        break
            if len(contradictions) >= 10:
                break

    if contradictions:
        issues.append({
            "severity": "warning",
            "message": f"[Heuristic] {len(contradictions)} potential numeric/staleness contradiction(s) detected across similar documents.",
        })

    return {
        "source_id":              source_id,
        "heuristics_note":        (
            "All quality signals are heuristic — they may produce false positives/negatives."
        ),
        "document_count":         document_count,
        "total_words":            total_words,
        "duplicate_groups":       dup_groups,
        "near_duplicate_pairs":   near_pairs,
        "freshness_distribution": freshness_dist,
        "short_documents":        short_docs,
        "injection_suspects":     injection_docs,
        "contradictions":         contradictions,
        "issues":                 issues,
    }


# ── Helper ────────────────────────────────────────────────────────────────────

def _summarise_quality(quality: dict) -> dict:
    """Return just the flag values from a quality dict (no snippets)."""
    if not quality:
        return {}
    return {
        "freshness":         (quality.get("freshness") or {}).get("flag"),
        "short_content":     (quality.get("short_content") or {}).get("flag"),
        "injection_suspect": (quality.get("injection_suspect") or {}).get("flag"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# DELETE /sources/{source_id}
# ─────────────────────────────────────────────────────────────────────────────

@router.delete(
    "/sources/{source_id}",
    summary="Delete a source and all associated documents, records, and index chunks",
)
def delete_source(
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Permanently delete a source belonging to the active tenant."""
    if auth.role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to delete sources.")

    query = db.query(Source).filter(Source.id == source_id)
    if auth.tenant_id == 1:
        query = query.filter((Source.tenant_id == 1) | (Source.tenant_id.is_(None)))
    else:
        query = query.filter(Source.tenant_id == auth.tenant_id)

    source = query.first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    # 1. Purge BM25 lexical cache + all chunks and vector embeddings
    run_ids = [r[0] for r in db.query(IndexRun.id).filter(IndexRun.source_id == source_id).all()]
    if run_ids:
        from retrieval.lexical import get_lexical_retriever
        lex = get_lexical_retriever()
        if hasattr(lex, "invalidate_runs"):
            lex.invalidate_runs(run_ids)
    db.query(Chunk).filter(Chunk.source_id == source_id).delete(synchronize_session=False)

    # 2. Purge all index runs
    db.query(IndexRun).filter(IndexRun.source_id == source_id).delete(synchronize_session=False)

    # 3. Purge space attachments
    db.query(SpaceSource).filter(SpaceSource.source_id == source_id).delete(synchronize_session=False)

    # 4. Purge transform logs and cleaning proposals
    proposal_ids = [
        r[0]
        for r in db.query(CleaningProposal.id).filter(CleaningProposal.source_id == source_id).all()
    ]
    if proposal_ids:
        db.query(TransformLog).filter(TransformLog.proposal_id.in_(proposal_ids)).delete(
            synchronize_session=False
        )
    db.query(CleaningProposal).filter(CleaningProposal.source_id == source_id).delete(synchronize_session=False)

    # Collect stored bucket keys / local paths before deleting DB metadata
    storage_keys = set()
    local_paths = set()
    doc_rows = db.query(Document.metadata_).filter(Document.source_id == source_id).all()
    for (meta,) in doc_rows:
        if isinstance(meta, dict):
            sk = meta.get("storage_key") or meta.get("_storage_key")
            lp = meta.get("local_path") or meta.get("_local_path")
            if sk:
                storage_keys.add(str(sk))
            if lp:
                local_paths.add(str(lp))

    file_id = source.file_id
    if file_id:
        qr_rows = db.query(QualityReport.report).filter(QualityReport.file_id == file_id).all()
        for (rep,) in qr_rows:
            if isinstance(rep, dict):
                sk = rep.get("_storage_key") or rep.get("storage_key")
                lp = rep.get("_local_path") or rep.get("local_path")
                if sk:
                    storage_keys.add(str(sk))
                if lp:
                    local_paths.add(str(lp))

    # 5. Purge documents and records
    db.query(Document).filter(Document.source_id == source_id).delete(synchronize_session=False)
    db.query(Record).filter(Record.source_id == source_id).delete(synchronize_session=False)

    db.delete(source)
    db.flush()

    if file_id:
        db.query(QualityReport).filter(QualityReport.file_id == file_id).delete(
            synchronize_session=False
        )
        db.query(FileRecord).filter(FileRecord.id == file_id).delete(
            synchronize_session=False
        )

    db.commit()

    # Best-effort cleanup of Supabase Storage object(s) and local disk files after commit
    if storage_keys:
        from storage import delete_from_supabase
        for sk in storage_keys:
            delete_from_supabase(sk)
    if local_paths:
        from pathlib import Path
        for lp in local_paths:
            try:
                Path(lp).unlink(missing_ok=True)
            except OSError:
                pass

    from generation.cache import invalidate_semantic_cache
    invalidate_semantic_cache(db, tenant_id=auth.tenant_id, source_id=source_id)
    return {"deleted": True, "source_id": source_id}


@router.post(
    "/sources/{source_id}/versions/{version_no}/activate",
    summary="Activate / rollback a source to an earlier version by creating a new snapshot",
)
def activate_source_version(
    source_id: int,
    version_no: int,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """Clone records/documents from `version_no` into a new immutable latest version."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    target_ver = (
        db.query(SourceVersion)
        .filter(SourceVersion.source_id == source_id, SourceVersion.version_no == version_no)
        .first()
    )
    if not target_ver:
        raise HTTPException(status_code=404, detail=f"Version {version_no} not found for source {source_id}.")

    max_ver = (
        db.query(func.max(SourceVersion.version_no))
        .filter(SourceVersion.source_id == source_id)
        .scalar()
        or version_no
    )
    new_version = int(max_ver) + 1

    recs = (
        db.query(Record)
        .filter(Record.source_id == source_id, Record.version_no == version_no)
        .order_by(Record.id.asc())
        .all()
    )
    for r in recs:
        db.add(
            Record(
                tenant_id=r.tenant_id or tenant_id,
                source_id=source_id,
                row_index=r.row_index,
                data=safe_json(r.data),
                version_no=new_version,
                status=r.status,
                metadata_=safe_json(r.metadata_),
            )
        )

    docs = (
        db.query(Document)
        .filter(Document.source_id == source_id, Document.version_no == version_no)
        .order_by(Document.id.asc())
        .all()
    )
    for d in docs:
        db.add(
            Document(
                tenant_id=d.tenant_id or tenant_id,
                source_id=source_id,
                modality=d.modality,
                title=d.title,
                content=d.content,
                page_number=d.page_number,
                word_count=d.word_count,
                content_hash=d.content_hash,
                published_at=d.published_at,
                freshness=d.freshness,
                version_no=new_version,
                status=d.status,
                metadata_=safe_json(d.metadata_),
            )
        )

    db.add(
        SourceVersion(
            tenant_id=tenant_id,
            source_id=source_id,
            version_no=new_version,
            parent_version=version_no,
            note=f"Rollback/activated from v{version_no}",
            profile=safe_json(target_ver.profile),
        )
    )
    db.commit()
    from generation.cache import invalidate_semantic_cache
    invalidate_semantic_cache(db, tenant_id=tenant_id, source_id=source_id)
    return {
        "source_id": source_id,
        "activated_from_version": version_no,
        "new_version": new_version,
        "records_restored": len(recs),
        "documents_restored": len(docs),
    }


@router.post(
    "/sources/{source_id}/refresh",
    summary="Incremental web re-crawl for URL sources using ETag / Last-Modified / content_hash",
)
def refresh_url_source(
    source_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """Re-fetch a web URL source conditionally and create a new version only if content changed."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")
    if not source.origin or not (source.origin.startswith("http://") or source.origin.startswith("https://")):
        raise HTTPException(status_code=400, detail="Only http(s) URL sources can be refreshed.")

    from crawler.fetcher import DelayTracker, fetch_page
    from crawler.ssrf_guard import validate_url
    from indexing.chunker import compute_content_hash
    import httpx

    try:
        validate_url(source.origin)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    latest_doc = (
        db.query(Document)
        .filter(Document.source_id == source_id, Document.status == "active")
        .order_by(Document.version_no.desc(), Document.id.desc())
        .first()
    )
    prev_hash = latest_doc.content_hash if latest_doc else None

    with httpx.Client(timeout=15.0, follow_redirects=False) as client:
        res = fetch_page(source.origin, client, DelayTracker())

    if not res.get("ok"):
        raise HTTPException(status_code=502, detail=res.get("error") or "Failed to fetch target URL.")

    from crawler.extractor import extract_content, sanitize_crawled_text
    raw_html = res.get("content") or ""
    extracted_refresh = extract_content(
        raw_html,
        source.origin,
        last_modified_header=res.get("last_modified"),
    )
    body = sanitize_crawled_text(extracted_refresh.get("text") or raw_html)
    new_hash = compute_content_hash(body)
    if prev_hash and new_hash == prev_hash:
        return {"source_id": source_id, "changed": False, "content_hash": new_hash}

    max_ver = (
        db.query(func.max(SourceVersion.version_no))
        .filter(SourceVersion.source_id == source_id)
        .scalar()
        or 1
    )
    new_ver = int(max_ver) + 1
    db.add(
        Document(
            tenant_id=tenant_id,
            source_id=source_id,
            modality="web",
            title=extracted_refresh.get("title") or source.name,
            content=body,
            word_count=len(body.split()),
            content_hash=new_hash,
            version_no=new_ver,
            status="active",
            metadata_={"url": source.origin, "origin": "web_crawl"},
        )
    )
    db.add(
        SourceVersion(
            tenant_id=tenant_id,
            source_id=source_id,
            version_no=new_ver,
            parent_version=int(max_ver),
            note="Incremental web refresh",
            profile={"url": source.origin, "content_hash": new_hash},
        )
    )
    db.commit()
    from generation.cache import invalidate_semantic_cache
    invalidate_semantic_cache(db, tenant_id=tenant_id, source_id=source_id)
    return {"source_id": source_id, "changed": True, "new_version": new_ver, "content_hash": new_hash}


@router.post(
    "/sources/{source_id}/diff-check",
    summary="Replay recent queries against previous vs latest index run to detect regressions",
)
def diff_check_source(
    source_id: int,
    limit: int = 10,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """Compare retrieval & evidence gate outcomes between the two latest completed IndexRuns."""
    from db import QueryRecord
    from retrieval.pipeline import execute_pipeline

    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    source = db.query(Source).filter(Source.id == source_id, Source.tenant_id == tenant_id).first()
    if not source:
        raise HTTPException(status_code=404, detail=f"Source {source_id} not found.")

    runs = (
        db.query(IndexRun)
        .filter(IndexRun.source_id == source_id, IndexRun.status == "completed")
        .order_by(IndexRun.id.desc())
        .limit(2)
        .all()
    )
    if len(runs) < 2:
        return {"source_id": source_id, "comparable": False, "reason": "Need at least 2 completed index runs to compare.", "diffs": []}

    new_run, old_run = runs[0], runs[1]
    recent_qs = (
        db.query(QueryRecord)
        .filter(QueryRecord.tenant_id == tenant_id)
        .order_by(QueryRecord.id.desc())
        .limit(50)
        .all()
    )
    matched_qs = [q for q in recent_qs if source_id in (q.source_ids or [])][: max(1, min(limit, 20))]

    diffs = []
    regressions = 0
    for q in matched_qs:
        old_chunks, old_ev, _, _ = execute_pipeline(db=db, question=q.question, source_ids=[source_id], index_run_id=old_run.id, strategy="dense", top_k=5)
        new_chunks, new_ev, _, _ = execute_pipeline(db=db, question=q.question, source_ids=[source_id], index_run_id=new_run.id, strategy="dense", top_k=5)
        old_pass = bool(old_ev.get("passed"))
        new_pass = bool(new_ev.get("passed"))
        if old_pass and not new_pass:
            regressions += 1
        diffs.append({
            "query_id": q.id,
            "question": q.question,
            "old_passed": old_pass,
            "new_passed": new_pass,
            "old_top_score": old_chunks[0]["score"] if old_chunks else 0.0,
            "new_top_score": new_chunks[0]["score"] if new_chunks else 0.0,
            "regressed": (old_pass and not new_pass),
        })

    return {
        "source_id": source_id,
        "comparable": True,
        "old_run_id": old_run.id,
        "new_run_id": new_run.id,
        "checked_queries": len(diffs),
        "regressions": regressions,
        "diffs": diffs,
    }
