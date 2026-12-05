"""
routers/spaces.py — Spaces management endpoints for Ragify Console.
"""

from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, Space, SpaceSource, Source, AssistantSpace, Chunk, IndexRun
from auth.dependencies import get_current_auth, AuthContext

router = APIRouter(prefix="/spaces", tags=["spaces"])


class SpaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None


class SpaceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None


class AttachSourcesRequest(BaseModel):
    source_ids: List[int]


@router.get("", summary="List spaces for current tenant")
def list_spaces(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    spaces = db.query(Space).filter(Space.tenant_id == auth.tenant_id).order_by(Space.created_at.desc()).all()
    results = []
    for s in spaces:
        src_count = db.query(SpaceSource).filter(SpaceSource.space_id == s.id).count()
        ast_count = db.query(AssistantSpace).filter(AssistantSpace.space_id == s.id).count()
        results.append({
            "id": s.id,
            "name": s.name,
            "slug": s.slug,
            "description": s.description,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "sources_count": src_count,
            "assistants_count": ast_count,
        })
    return results


@router.post("", summary="Create a new knowledge space")
def create_space(
    req: SpaceCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to create spaces")

    if not auth.tenant_id:
        raise HTTPException(status_code=400, detail="Active tenant context is required")

    clean_slug = req.slug.strip().lower()
    existing = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.slug == clean_slug).first()
    if existing:
        raise HTTPException(status_code=400, detail="Space with this slug already exists")

    sp = Space(
        tenant_id=auth.tenant_id,
        name=req.name.strip(),
        slug=clean_slug,
        description=req.description,
        created_at=datetime.now(timezone.utc),
    )
    db.add(sp)
    db.commit()
    db.refresh(sp)
    return {
        "id": sp.id,
        "name": sp.name,
        "slug": sp.slug,
        "description": sp.description,
        "created_at": sp.created_at.isoformat(),
        "sources_count": 0,
        "assistants_count": 0,
    }


@router.get("/{space_id}", summary="Get space details and attached sources")
def get_space(
    space_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == space_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Space not found")

    sources = (
        db.query(Source)
        .join(SpaceSource, SpaceSource.source_id == Source.id)
        .filter(SpaceSource.space_id == sp.id)
        .order_by(Source.created_at.desc())
        .all()
    )

    ast_count = db.query(AssistantSpace).filter(AssistantSpace.space_id == sp.id).count()

    source_items = []
    total_chunks = 0
    for s in sources:
        chunks_count = db.query(Chunk).filter(Chunk.source_id == s.id).count()
        total_chunks += chunks_count
        has_index = (
            db.query(IndexRun)
            .filter(IndexRun.source_id == s.id, IndexRun.status == "completed")
            .first()
            is not None
        )
        source_items.append({
            "id": s.id,
            "name": s.name,
            "source_type": s.source_type,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "is_indexed": has_index or chunks_count > 0,
            "chunks_count": chunks_count,
        })

    return {
        "id": sp.id,
        "name": sp.name,
        "slug": sp.slug,
        "description": sp.description,
        "created_at": sp.created_at.isoformat() if sp.created_at else None,
        "sources_count": len(source_items),
        "total_chunks": total_chunks,
        "assistants_count": ast_count,
        "sources": source_items,
    }


@router.patch("/{space_id}", summary="Update space metadata")
def update_space(
    space_id: int,
    req: SpaceUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to update spaces")

    sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == space_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Space not found")

    if req.name is not None:
        sp.name = req.name.strip()
    if req.description is not None:
        sp.description = req.description

    db.commit()
    db.refresh(sp)
    return {"id": sp.id, "name": sp.name, "description": sp.description}


@router.delete("/{space_id}", summary="Delete space")
def delete_space(
    space_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to delete spaces")

    sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == space_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Space not found")

    db.delete(sp)
    db.commit()
    return {"message": "Space deleted successfully"}


@router.post("/{space_id}/sources", summary="Attach sources to a space")
def attach_sources(
    space_id: int,
    req: AttachSourcesRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == space_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Space not found")

    for src_id in req.source_ids:
        # Check source exists for this tenant
        src = db.query(Source).filter(Source.tenant_id == auth.tenant_id, Source.id == src_id).first()
        if not src:
            continue
        existing = db.query(SpaceSource).filter(SpaceSource.space_id == sp.id, SpaceSource.source_id == src.id).first()
        if not existing:
            ss = SpaceSource(
                tenant_id=auth.tenant_id,
                space_id=sp.id,
                source_id=src.id,
                created_at=datetime.now(timezone.utc),
            )
            db.add(ss)

    db.commit()
    return {"message": "Sources attached successfully"}


@router.put("/{space_id}/sources", summary="Synchronize the complete list of sources for a space")
def sync_space_sources(
    space_id: int,
    req: AttachSourcesRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == space_id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Space not found")

    target_set = set(req.source_ids)
    current_links = db.query(SpaceSource).filter(
        SpaceSource.tenant_id == auth.tenant_id,
        SpaceSource.space_id == sp.id,
    ).all()
    current_map = {link.source_id: link for link in current_links}

    # Delete unselected links
    for sid, link in current_map.items():
        if sid not in target_set:
            db.delete(link)

    # Add newly selected links
    for sid in target_set:
        if sid not in current_map:
            src = db.query(Source).filter(Source.tenant_id == auth.tenant_id, Source.id == sid).first()
            if src:
                db.add(
                    SpaceSource(
                        tenant_id=auth.tenant_id,
                        space_id=sp.id,
                        source_id=sid,
                        created_at=datetime.now(timezone.utc),
                    )
                )

    db.commit()
    return {"message": "Space sources synchronized successfully"}


@router.delete("/{space_id}/sources/{source_id}", summary="Detach a single source from a space")
def detach_space_source(
    space_id: int,
    source_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    link = db.query(SpaceSource).filter(
        SpaceSource.tenant_id == auth.tenant_id,
        SpaceSource.space_id == space_id,
        SpaceSource.source_id == source_id,
    ).first()
    if not link:
        raise HTTPException(status_code=404, detail="Document is not attached to this space")

    db.delete(link)
    db.commit()
    return {"message": "Document removed from space"}
