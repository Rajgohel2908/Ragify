"""
auth/quotas.py — Workspace resource quota checks (document limits, admin bypass).
"""

from typing import Any, Dict
from fastapi import HTTPException
from sqlalchemy.orm import Session

import config
from auth.dependencies import AuthContext
from db import Source, Tenant


def get_document_quota_status(db: Session, auth: AuthContext, tenant_id: int) -> Dict[str, Any]:
    """
    Compute current document usage and upload eligibility for a workspace.

    Admins (`User.is_platform_admin` or workspace `role == "admin"`) have no limit.
    Standard workspace accounts (`owner`, `member`, `viewer`) default to
    `config.MAX_DOCUMENTS_DEFAULT` (3) unless overridden in `Tenant.limits["max_documents"]`.
    """
    role = (getattr(auth, "role", None) or "").strip().lower()
    is_unlimited = bool(getattr(auth, "is_platform_admin", False) or role == "admin")

    used_documents = int(
        db.query(Source).filter(Source.tenant_id == tenant_id).count()
    )

    if is_unlimited:
        return {
            "used_documents": used_documents,
            "max_documents": None,
            "is_unlimited": True,
            "can_upload": True,
        }

    limits: Dict[str, Any] = {}
    auth_tenant = getattr(auth, "tenant", None)
    if auth_tenant is not None and isinstance(getattr(auth_tenant, "limits", None), dict):
        limits = auth_tenant.limits
    else:
        row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if row and isinstance(row.limits, dict):
            limits = row.limits

    default_max = int(getattr(config, "MAX_DOCUMENTS_DEFAULT", 3))
    raw_limit = limits.get("max_documents")
    if raw_limit is None:
        max_documents = default_max
    else:
        try:
            max_documents = int(raw_limit)
        except (TypeError, ValueError):
            max_documents = default_max

    if max_documents < 0:
        return {
            "used_documents": used_documents,
            "max_documents": None,
            "is_unlimited": True,
            "can_upload": True,
        }

    return {
        "used_documents": used_documents,
        "max_documents": max_documents,
        "is_unlimited": False,
        "can_upload": used_documents < max_documents,
    }


def enforce_document_upload_quota(db: Session, auth: AuthContext, tenant_id: int) -> None:
    """Raise HTTP 403 if the workspace has reached its allowed document limit."""
    quota = get_document_quota_status(db, auth, tenant_id)
    if not quota["can_upload"]:
        limit = quota["max_documents"]
        raise HTTPException(
            status_code=403,
            detail=(
                f"Document limit reached (maximum {limit} documents per workspace). "
                "Delete an existing document before uploading another."
            ),
        )
