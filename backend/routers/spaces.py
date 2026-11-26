"""
routers/spaces.py — Spaces management endpoints for Locus Console.
"""

from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, Space, SpaceSource, Source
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
    return [
        {
            "id": s.id,
            "name": s.name,
            "slug": s.slug,
            "description": s.description,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in spaces
    ]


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
        .all()
    )

    return {
        "id": sp.id,
        "name": sp.name,
        "slug": sp.slug,
        "description": sp.description,
        "created_at": sp.created_at.isoformat() if sp.created_at else None,
        "sources": [
            {"id": s.id, "name": s.name, "source_type": s.source_type}
            for s in sources
        ],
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
