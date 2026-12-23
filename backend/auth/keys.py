"""
keys.py — API key issuance, hashing, and validation for Ragify.

Key formats:
- Publishable: ragify_pk_<base62> (client-side, restricted to allowed_origins)
- Secret:      ragify_sk_<base62> (server-side, bearer auth)
  (Legacy locus_pk_ / locus_sk_ prefixes are also accepted on validation.)

Security:
- Raw keys are generated with secrets.token_urlsafe(32) and NEVER stored.
- Only the SHA-256 hash is stored in api_keys.key_hash.
- Masked prefix ragify_pk_*** or ragify_sk_*** is preserved for UI identification.
"""

import secrets
import hashlib
import string
from typing import Tuple, Optional, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from fastapi import HTTPException, Request

from db import ApiKey, Tenant


def _generate_secret_token(prefix: str, length: int = 32) -> str:
    """Generate random base62/urlsafe key string with prefix."""
    # Use secrets for cryptographically strong random token
    alphabet = string.ascii_letters + string.digits
    rand_chars = "".join(secrets.choice(alphabet) for _ in range(length))
    return f"{prefix}_{rand_chars}"


def hash_key(raw_key: str) -> str:
    """Compute SHA-256 hash of an API key."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def generate_api_key(
    db: Session,
    tenant_id: int,
    name: str,
    kind: str,  # 'pk' | 'sk'
    allowed_origins: Optional[List[str]] = None,
    allowed_space_ids: Optional[List[int]] = None,
    default_assistant_id: Optional[int] = None,
    persona_config: Optional[dict] = None,
    rate_limit_rpm: int = 60,
    expires_at: Optional[datetime] = None,
) -> Tuple[str, ApiKey]:
    """
    Generate and store a new API key.
    Returns (raw_key, api_key_record). The raw_key must be shown once to the user and never stored.
    """
    if kind not in ("pk", "sk"):
        raise ValueError("API key kind must be 'pk' or 'sk'")

    prefix = f"ragify_{kind}"
    raw_key = _generate_secret_token(prefix, length=36)
    k_hash = hash_key(raw_key)
    k_prefix = raw_key[:13]  # e.g. ragify_pk_abc

    key_record = ApiKey(
        tenant_id=tenant_id,
        key_hash=k_hash,
        key_prefix=k_prefix,
        name=name,
        kind=kind,
        allowed_origins=allowed_origins or [],
        allowed_space_ids=allowed_space_ids or [],
        default_assistant_id=default_assistant_id,
        persona_config=persona_config or {},
        rate_limit_rpm=rate_limit_rpm,
        expires_at=expires_at,
        created_at=datetime.now(timezone.utc),
    )
    db.add(key_record)
    db.commit()
    db.refresh(key_record)
    return raw_key, key_record


def validate_api_key(
    db: Session,
    raw_key: str,
    expected_kind: Optional[str] = None,
    origin: Optional[str] = None,
) -> ApiKey:
    """
    Validate raw API key against stored hash, expiry, revocation, and origin restrictions.
    Throws HTTPException(401 or 403) on any failure.
    """
    if not raw_key or not raw_key.startswith(("ragify_pk_", "ragify_sk_", "locus_pk_", "locus_sk_")):
        raise HTTPException(status_code=401, detail="Invalid API key format")

    k_hash = hash_key(raw_key)
    key_record = db.query(ApiKey).filter(ApiKey.key_hash == k_hash).first()

    if not key_record:
        raise HTTPException(status_code=401, detail="Invalid API key")

    now = datetime.now(timezone.utc)
    if key_record.revoked_at is not None:
        raise HTTPException(status_code=401, detail="API key has been revoked")

    if key_record.expires_at is not None:
        exp = key_record.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            raise HTTPException(status_code=401, detail="API key has expired")

    tenant = db.query(Tenant).filter(Tenant.id == key_record.tenant_id).first()
    if not tenant or getattr(tenant, "status", "active") != "active":
        raise HTTPException(status_code=403, detail="Workspace is suspended")

    if expected_kind and key_record.kind != expected_kind:
        if expected_kind == "sk" and key_record.kind == "pk":
            raise HTTPException(
                status_code=403,
                detail="Publishable API keys (ragify_pk_) cannot access server endpoints. Use a secret key (ragify_sk_)."
            )
        raise HTTPException(status_code=403, detail=f"API key must be of kind '{expected_kind}'")

    # If publishable key and allowed_origins is configured, enforce origin match
    if key_record.kind == "pk" and key_record.allowed_origins:
        if not origin:
            raise HTTPException(
                status_code=403,
                detail="Origin header required for publishable API key requests"
            )
        # Normalize origin for comparison
        norm_origin = origin.rstrip("/").lower()
        allowed = [o.rstrip("/").lower() for o in key_record.allowed_origins]
        if norm_origin not in allowed and "*" not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Origin '{origin}' not permitted for this publishable API key"
            )

    # Touch last_used_at
    try:
        key_record.last_used_at = now
        db.commit()
    except Exception:
        db.rollback()

    return key_record
