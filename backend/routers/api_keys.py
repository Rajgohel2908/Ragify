"""
routers/api_keys.py — API Key management endpoints for Ragify Console.
Supports per-key Knowledge Space scoping, default Assistant binding, and
website personalization defaults (diagrams and chat sharing remain disabled).
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, ApiKey, Space, Assistant
from auth.dependencies import get_current_auth, AuthContext
from auth.keys import generate_api_key

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class PersonaConfig(BaseModel):
    assistant_name: Optional[str] = Field(default=None, max_length=80)
    tone: str = Field(default="professional", pattern="^(professional|friendly|concise|custom)$")
    custom_instructions: Optional[str] = Field(default=None, max_length=1000)
    response_language: Optional[str] = Field(default="auto", max_length=40)
    allow_client_overrides: bool = False


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    kind: str = Field(..., pattern="^(pk|sk)$")
    allowed_origins: List[str] = Field(default_factory=list)
    allowed_space_ids: List[int] = Field(default_factory=list)
    default_assistant_id: Optional[int] = None
    persona_config: Optional[PersonaConfig] = None
    rate_limit_rpm: int = 60


class ApiKeyUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    allowed_origins: Optional[List[str]] = None
    allowed_space_ids: Optional[List[int]] = None
    default_assistant_id: Optional[int] = None
    persona_config: Optional[PersonaConfig] = None
    rate_limit_rpm: Optional[int] = None


def _validate_spaces_and_assistant(
    db: Session,
    tenant_id: int,
    space_ids: Optional[List[int]],
    assistant_id: Optional[int],
) -> tuple[List[int], Optional[int]]:
    clean_spaces: List[int] = []
    if space_ids:
        unique_ids = sorted({int(sid) for sid in space_ids})
        found = (
            db.query(Space.id)
            .filter(Space.tenant_id == tenant_id, Space.id.in_(unique_ids))
            .all()
        )
        found_set = {r[0] for r in found}
        missing = [sid for sid in unique_ids if sid not in found_set]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid space_ids for this workspace: {missing}",
            )
        clean_spaces = unique_ids

    clean_assistant: Optional[int] = None
    if assistant_id is not None:
        asst = (
            db.query(Assistant)
            .filter(Assistant.tenant_id == tenant_id, Assistant.id == assistant_id)
            .first()
        )
        if not asst:
            raise HTTPException(status_code=400, detail="Selected default assistant not found in workspace")
        clean_assistant = asst.id

    return clean_spaces, clean_assistant


def _serialize_key(k: ApiKey, space_name_map: Dict[int, str], asst_map: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    sids = [int(x) for x in (getattr(k, "allowed_space_ids", None) or [])]
    aid = getattr(k, "default_assistant_id", None)
    return {
        "id": k.id,
        "name": k.name,
        "key_prefix": k.key_prefix,
        "kind": k.kind,
        "allowed_origins": k.allowed_origins or [],
        "allowed_space_ids": sids,
        "allowed_spaces": [{"id": sid, "name": space_name_map.get(sid, f"Space #{sid}")} for sid in sids],
        "default_assistant_id": aid,
        "default_assistant": asst_map.get(aid) if aid else None,
        "persona_config": getattr(k, "persona_config", None) or {},
        "rate_limit_rpm": k.rate_limit_rpm,
        "created_at": k.created_at.isoformat() if k.created_at else None,
        "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        "revoked": k.revoked_at is not None,
    }


@router.get("", summary="List API keys for current tenant")
def list_api_keys(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to view API keys")

    keys = (
        db.query(ApiKey)
        .filter(ApiKey.tenant_id == auth.tenant_id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    spaces = db.query(Space.id, Space.name).filter(Space.tenant_id == auth.tenant_id).all()
    space_map = {r[0]: r[1] for r in spaces}
    assts = db.query(Assistant.id, Assistant.name, Assistant.slug).filter(Assistant.tenant_id == auth.tenant_id).all()
    asst_map = {r[0]: {"id": r[0], "name": r[1], "slug": r[2]} for r in assts}

    return [_serialize_key(k, space_map, asst_map) for k in keys]


@router.post("", summary="Create a new API key (reveals raw key once)")
def create_api_key_endpoint(
    req: ApiKeyCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to create API keys")

    clean_spaces, clean_assistant = _validate_spaces_and_assistant(
        db, auth.tenant_id, req.allowed_space_ids, req.default_assistant_id
    )
    persona_dict = req.persona_config.model_dump(exclude_none=True) if req.persona_config else {}

    raw_key, key_rec = generate_api_key(
        db=db,
        tenant_id=auth.tenant_id,
        name=req.name,
        kind=req.kind,
        allowed_origins=req.allowed_origins,
        allowed_space_ids=clean_spaces,
        default_assistant_id=clean_assistant,
        persona_config=persona_dict,
        rate_limit_rpm=req.rate_limit_rpm,
    )

    return {
        "id": key_rec.id,
        "name": key_rec.name,
        "key_prefix": key_rec.key_prefix,
        "kind": key_rec.kind,
        "allowed_space_ids": clean_spaces,
        "default_assistant_id": clean_assistant,
        "persona_config": persona_dict,
        "raw_key": raw_key,  # Shown only once upon creation
        "created_at": key_rec.created_at.isoformat(),
    }


@router.patch("/{key_id}", summary="Update API key spaces, assistant binding, or personalization")
def update_api_key_endpoint(
    key_id: int,
    req: ApiKeyUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to update API keys")

    key_rec = (
        db.query(ApiKey)
        .filter(ApiKey.tenant_id == auth.tenant_id, ApiKey.id == key_id)
        .first()
    )
    if not key_rec:
        raise HTTPException(status_code=404, detail="API key not found")

    if req.name is not None:
        key_rec.name = req.name
    if req.allowed_origins is not None:
        key_rec.allowed_origins = req.allowed_origins
    if req.rate_limit_rpm is not None:
        key_rec.rate_limit_rpm = req.rate_limit_rpm

    if req.allowed_space_ids is not None or "default_assistant_id" in req.model_fields_set:
        spaces_in = req.allowed_space_ids if req.allowed_space_ids is not None else (key_rec.allowed_space_ids or [])
        asst_in = req.default_assistant_id if "default_assistant_id" in req.model_fields_set else key_rec.default_assistant_id
        clean_spaces, clean_assistant = _validate_spaces_and_assistant(
            db, auth.tenant_id, spaces_in, asst_in
        )
        key_rec.allowed_space_ids = clean_spaces
        key_rec.default_assistant_id = clean_assistant

    if req.persona_config is not None:
        key_rec.persona_config = req.persona_config.model_dump(exclude_none=True)

    db.commit()
    db.refresh(key_rec)

    spaces = db.query(Space.id, Space.name).filter(Space.tenant_id == auth.tenant_id).all()
    assts = db.query(Assistant.id, Assistant.name, Assistant.slug).filter(Assistant.tenant_id == auth.tenant_id).all()
    return _serialize_key(
        key_rec,
        {r[0]: r[1] for r in spaces},
        {r[0]: {"id": r[0], "name": r[1], "slug": r[2]} for r in assts},
    )


@router.delete("/{key_id}", summary="Revoke an API key")
def revoke_api_key_endpoint(
    key_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to revoke API keys")

    key_rec = db.query(ApiKey).filter(ApiKey.tenant_id == auth.tenant_id, ApiKey.id == key_id).first()
    if not key_rec:
        raise HTTPException(status_code=404, detail="API key not found")

    key_rec.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "API key revoked successfully"}
