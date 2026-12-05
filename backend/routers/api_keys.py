"""
routers/api_keys.py — API Key management endpoints for Ragify Console.
"""

from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, ApiKey
from auth.dependencies import get_current_auth, AuthContext
from auth.keys import generate_api_key

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    kind: str = Field(..., pattern="^(pk|sk)$")
    allowed_origins: List[str] = Field(default_factory=list)
    rate_limit_rpm: int = 60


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
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "kind": k.kind,
            "allowed_origins": k.allowed_origins,
            "rate_limit_rpm": k.rate_limit_rpm,
            "created_at": k.created_at.isoformat() if k.created_at else None,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "revoked": k.revoked_at is not None,
        }
        for k in keys
    ]


@router.post("", summary="Create a new API key (reveals raw key once)")
def create_api_key_endpoint(
    req: ApiKeyCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to create API keys")

    raw_key, key_rec = generate_api_key(
        db=db,
        tenant_id=auth.tenant_id,
        name=req.name,
        kind=req.kind,
        allowed_origins=req.allowed_origins,
        rate_limit_rpm=req.rate_limit_rpm,
    )

    return {
        "id": key_rec.id,
        "name": key_rec.name,
        "key_prefix": key_rec.key_prefix,
        "kind": key_rec.kind,
        "raw_key": raw_key,  # Shown only once upon creation
        "created_at": key_rec.created_at.isoformat(),
    }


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
