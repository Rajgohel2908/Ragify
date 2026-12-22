"""
routers/tenants.py — Tenant membership, invitation, and workspace lifecycle endpoints.

Endpoints:
- GET    /tenants/{tenant_id}/members
- GET    /tenants/{tenant_id}/invites
- POST   /tenants/{tenant_id}/invites
- DELETE /tenants/{tenant_id}
"""

import re
from datetime import datetime, timedelta
import secrets
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

import config
from db import (
    get_db, Assistant, EmailToken, Membership, QualityReport, QueryRecord,
    Space, Tenant, User, TenantWebhook, set_tenant_context,
)
from auth.audit import log_auth_event
from auth.dependencies import AuthContext, get_current_auth, require_role
from auth.mailer import get_mailer
from auth.quotas import get_document_quota_status
from auth.session import clear_auth_cookies, hash_token, revoke_all_user_sessions
from generation.llm import apply_llm_config_update, serialize_llm_config, test_llm_connection

router = APIRouter(prefix="/tenants", tags=["tenants"])


class TenantInviteRequest(BaseModel):
    email: EmailStr
    role: str = "member"


class TenantUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=80)


class MemberRoleUpdateRequest(BaseModel):
    role: str


class WorkspaceLLMSettingsRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    clear_api_key: bool = False
    allow_diagrams: Optional[bool] = None


class LLMTestRequest(BaseModel):
    provider: str = "gemini"
    model: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    use_saved_key: bool = False


def _assert_tenant_access(auth: AuthContext, tenant_id: int) -> None:
    if not auth.tenant or auth.tenant.id != tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access to this workspace is denied.")


@router.get("/{tenant_id}/members")
def list_tenant_members(
    tenant_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(Membership.tenant_id == tenant_id)
        .order_by(Membership.created_at.asc())
        .all()
    )
    return [
        {
            "user_id": u.id,
            "email": u.email,
            "display_name": u.display_name,
            "role": m.role,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m, u in rows
    ]


@router.get("/{tenant_id}/invites")
def list_tenant_invites(
    tenant_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    now = datetime.utcnow()
    rows = (
        db.query(EmailToken)
        .filter(
            EmailToken.tenant_id == tenant_id,
            EmailToken.purpose == "invite",
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > now,
        )
        .order_by(EmailToken.created_at.desc())
        .all()
    )
    return [
        {
            "id": inv.id,
            "email": inv.email,
            "role": inv.role or "member",
            "expires_at": inv.expires_at.isoformat() if inv.expires_at else None,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        }
        for inv in rows
    ]


@router.post("/{tenant_id}/invites", status_code=status.HTTP_201_CREATED)
def create_tenant_invite(
    tenant_id: int,
    req: TenantInviteRequest,
    request: Request,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)

    role = req.role.strip().lower()
    if role not in ("owner", "admin", "member", "viewer"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role.")
    if role == "owner" and auth.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can invite another owner.")

    email_norm = str(req.email).strip().lower()
    existing_member = (
        db.query(Membership)
        .join(User, User.id == Membership.user_id)
        .filter(Membership.tenant_id == tenant_id, User.email.ilike(email_norm))
        .first()
    )
    if existing_member:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member of this workspace.")

    raw_token = secrets.token_urlsafe(32)
    token_rec = EmailToken(
        tenant_id=tenant_id,
        purpose="invite",
        email=email_norm,
        role=role,
        token_hash=hash_token(raw_token),
        expires_at=datetime.utcnow() + timedelta(days=7),
        created_by=auth.user.id if auth.user else None,
    )
    db.add(token_rec)

    client_ip = request.client.host if request.client else None
    log_auth_event(
        db=db,
        event="invite_sent",
        user_id=auth.user.id if auth.user else None,
        tenant_id=tenant_id,
        ip=client_ip,
        user_agent=request.headers.get("user-agent"),
        details={"email": email_norm, "role": role},
    )
    db.commit()
    db.refresh(token_rec)

    try:
        mailer = get_mailer()
        invite_url = f"{config.FRONTEND_ORIGIN.rstrip('/')}/accept-invite?token={raw_token}"
        mailer.send_invite_email(
            to_email=email_norm,
            invite_url=invite_url,
            workspace_name=auth.tenant.name,
            inviter_name=auth.user.display_name or auth.user.email if auth.user else "Workspace Admin",
        )
    except Exception:
        pass

    return {
        "id": token_rec.id,
        "email": token_rec.email,
        "role": token_rec.role,
        "expires_at": token_rec.expires_at.isoformat(),
    }


@router.delete("/{tenant_id}", status_code=status.HTTP_200_OK)
def delete_tenant(
    tenant_id: int,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(require_role(["owner"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    if auth.user:
        revoke_all_user_sessions(db, auth.user.id)

    log_auth_event(
        db=db,
        event="tenant_deleted",
        user_id=auth.user.id if auth.user else None,
        tenant_id=None,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"deleted_tenant_id": tenant_id, "slug": tenant.slug},
    )
    db.delete(tenant)
    db.commit()

    clear_auth_cookies(response, is_secure=(request.url.scheme == "https"))
    return {"status": "deleted", "tenant_id": tenant_id}


class WebhookCreateRequest(BaseModel):
    url: str
    events: list[str] = ["sync_failed", "knowledge_gap_spike"]


def dispatch_tenant_webhooks(db: Session, tenant_id: int, event: str, payload: dict) -> int:
    """Best-effort dispatch to enabled tenant webhooks subscribed to `event`."""
    import httpx
    from crawler.ssrf_guard import validate_url

    hooks = (
        db.query(TenantWebhook)
        .filter(TenantWebhook.tenant_id == tenant_id, TenantWebhook.enabled == True)
        .all()
    )
    sent = 0
    for h in hooks:
        ev_list = h.events or []
        if ev_list and event not in ev_list and "*" not in ev_list:
            continue
        try:
            validate_url(h.url)
            with httpx.Client(timeout=5.0) as client:
                client.post(h.url, json={"event": event, "tenant_id": tenant_id, "payload": payload})
            sent += 1
        except Exception:
            pass
    return sent


@router.get("/{tenant_id}/webhooks")
def list_tenant_webhooks(
    tenant_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    rows = db.query(TenantWebhook).filter(TenantWebhook.tenant_id == tenant_id).order_by(TenantWebhook.id.desc()).all()
    return [
        {
            "id": w.id,
            "url": w.url,
            "events": w.events or [],
            "enabled": w.enabled,
            "created_at": w.created_at.isoformat() if w.created_at else None,
        }
        for w in rows
    ]


@router.post("/{tenant_id}/webhooks", status_code=status.HTTP_201_CREATED)
def create_tenant_webhook(
    tenant_id: int,
    req: WebhookCreateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    from crawler.ssrf_guard import validate_url
    try:
        validate_url(req.url.strip())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    hook = TenantWebhook(
        tenant_id=tenant_id,
        url=req.url.strip(),
        events=req.events or ["*"],
        enabled=True,
    )
    db.add(hook)
    db.commit()
    db.refresh(hook)
    return {"id": hook.id, "url": hook.url, "events": hook.events, "enabled": hook.enabled}


@router.delete("/{tenant_id}/webhooks/{webhook_id}", status_code=status.HTTP_200_OK)
def delete_tenant_webhook(
    tenant_id: int,
    webhook_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    hook = db.query(TenantWebhook).filter(TenantWebhook.id == webhook_id, TenantWebhook.tenant_id == tenant_id).first()
    if not hook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    db.delete(hook)
    db.commit()
    return {"deleted": True, "id": webhook_id}


@router.patch("/{tenant_id}")
def update_tenant(
    tenant_id: int,
    req: TenantUpdateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    if req.name is not None and req.name.strip():
        tenant.name = req.name.strip()[:100]
    if req.slug is not None and req.slug.strip():
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", req.slug.strip().lower()).strip("-")
        if len(clean_slug) < 2:
            raise HTTPException(status_code=400, detail="Workspace slug must have at least 2 alphanumeric characters.")
        conflict = db.query(Tenant).filter(Tenant.slug == clean_slug, Tenant.id != tenant_id).first()
        if conflict:
            raise HTTPException(status_code=409, detail="Workspace slug is already in use.")
        tenant.slug = clean_slug

    db.commit()
    db.refresh(tenant)
    return {"id": tenant.id, "name": tenant.name, "slug": tenant.slug, "plan": tenant.plan}


@router.get("/{tenant_id}/usage")
def get_tenant_usage(
    tenant_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    limits = dict(getattr(tenant, "limits", None) or {})

    doc_quota = get_document_quota_status(db, auth, tenant_id)
    assistants_count = int(db.query(Assistant).filter(Assistant.tenant_id == tenant_id).count())
    spaces_count = int(db.query(Space).filter(Space.tenant_id == tenant_id).count())
    members_count = int(db.query(Membership).filter(Membership.tenant_id == tenant_id).count())

    storage_bytes = 0
    for (rep,) in db.query(QualityReport.report).filter(QualityReport.tenant_id == tenant_id).all():
        if isinstance(rep, dict) and rep.get("file_size_bytes"):
            try:
                storage_bytes += int(rep["file_size_bytes"])
            except (TypeError, ValueError):
                pass

    since_30d = datetime.utcnow() - timedelta(days=30)
    queries_30d = int(
        db.query(QueryRecord)
        .filter(QueryRecord.tenant_id == tenant_id, QueryRecord.created_at >= since_30d)
        .count()
    )

    return {
        "documents": doc_quota,
        "assistants": {"used": assistants_count, "max": int(limits.get("max_assistants", 5))},
        "spaces": {"used": spaces_count, "max": int(limits.get("max_spaces", 10))},
        "members": {"used": members_count, "max": int(limits.get("max_users", 10))},
        "storage_bytes": storage_bytes,
        "queries_30d": queries_30d,
    }


@router.get("/{tenant_id}/llm-settings")
def get_workspace_llm_settings(
    tenant_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    settings = dict(getattr(tenant, "settings", None) or {})
    chat_defaults = settings.get("chat_defaults") if isinstance(settings.get("chat_defaults"), dict) else {}
    return {
        "llm": serialize_llm_config(settings, fallback_model=config.GEMINI_MODEL),
        "allow_diagrams": bool(chat_defaults.get("allow_diagrams", True)),
    }


@router.put("/{tenant_id}/llm-settings")
def update_workspace_llm_settings(
    tenant_id: int,
    req: WorkspaceLLMSettingsRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    cur_settings = dict(getattr(tenant, "settings", None) or {})
    try:
        updated_settings = apply_llm_config_update(
            cur_settings,
            provider=req.provider,
            model=req.model,
            api_key=req.api_key,
            base_url=req.base_url,
            clear_api_key=req.clear_api_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    chat_defaults = dict(updated_settings.get("chat_defaults") or {})
    if req.allow_diagrams is not None:
        chat_defaults["allow_diagrams"] = bool(req.allow_diagrams)
    updated_settings["chat_defaults"] = chat_defaults
    tenant.settings = updated_settings
    db.commit()
    db.refresh(tenant)

    return {
        "llm": serialize_llm_config(updated_settings, fallback_model=config.GEMINI_MODEL),
        "allow_diagrams": bool(chat_defaults.get("allow_diagrams", True)),
    }


@router.post("/{tenant_id}/llm-settings/test")
def test_workspace_llm_settings(
    tenant_id: int,
    req: LLMTestRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    stored_enc = None
    if req.use_saved_key:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        t_settings = getattr(tenant, "settings", None) or {}
        stored_enc = (t_settings.get("llm") or {}).get("api_key_encrypted") if isinstance(t_settings, dict) else None
    try:
        return test_llm_connection(
            provider=req.provider,
            model_name=req.model,
            api_key=req.api_key,
            base_url=req.base_url,
            stored_encrypted_key=stored_enc,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{tenant_id}/members/{member_user_id}")
def update_member_role(
    tenant_id: int,
    member_user_id: int,
    req: MemberRoleUpdateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    next_role = req.role.strip().lower()
    if next_role not in ("owner", "admin", "member", "viewer"):
        raise HTTPException(status_code=400, detail="Invalid role.")
    if next_role == "owner" and auth.role != "owner":
        raise HTTPException(status_code=403, detail="Only owners can assign the owner role.")

    m = (
        db.query(Membership)
        .filter(Membership.tenant_id == tenant_id, Membership.user_id == member_user_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Member not found.")
    if m.role == "owner" and next_role != "owner":
        if auth.role != "owner":
            raise HTTPException(status_code=403, detail="Only owners can change another owner's role.")
        owner_count = db.query(Membership).filter(Membership.tenant_id == tenant_id, Membership.role == "owner").count()
        if owner_count <= 1:
            raise HTTPException(status_code=400, detail="Workspace must retain at least one owner.")

    m.role = next_role
    db.commit()
    return {"user_id": member_user_id, "role": m.role}


@router.delete("/{tenant_id}/members/{member_user_id}")
def remove_member(
    tenant_id: int,
    member_user_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    if auth.user and member_user_id == auth.user.id:
        raise HTTPException(status_code=400, detail="You cannot remove yourself from the workspace.")

    m = (
        db.query(Membership)
        .filter(Membership.tenant_id == tenant_id, Membership.user_id == member_user_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Member not found.")
    if m.role == "owner":
        if auth.role != "owner":
            raise HTTPException(status_code=403, detail="Only owners can remove another owner.")
        owner_count = db.query(Membership).filter(Membership.tenant_id == tenant_id, Membership.role == "owner").count()
        if owner_count <= 1:
            raise HTTPException(status_code=400, detail="Workspace must retain at least one owner.")

    db.delete(m)
    db.commit()
    return {"removed": True, "user_id": member_user_id}


@router.delete("/{tenant_id}/invites/{invite_id}")
def revoke_tenant_invite(
    tenant_id: int,
    invite_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    inv = (
        db.query(EmailToken)
        .filter(EmailToken.id == invite_id, EmailToken.tenant_id == tenant_id, EmailToken.purpose == "invite")
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    db.delete(inv)
    db.commit()
    return {"revoked": True, "id": invite_id}


@router.post("/{tenant_id}/invites/{invite_id}/resend")
def resend_tenant_invite(
    tenant_id: int,
    invite_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    _assert_tenant_access(auth, tenant_id)
    set_tenant_context(db, tenant_id)
    inv = (
        db.query(EmailToken)
        .filter(
            EmailToken.id == invite_id,
            EmailToken.tenant_id == tenant_id,
            EmailToken.purpose == "invite",
            EmailToken.used_at.is_(None),
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Pending invitation not found.")

    raw_token = secrets.token_urlsafe(32)
    inv.token_hash = hash_token(raw_token)
    inv.expires_at = datetime.utcnow() + timedelta(days=7)
    db.commit()

    try:
        mailer = get_mailer()
        invite_url = f"{config.FRONTEND_ORIGIN.rstrip('/')}/accept-invite?token={raw_token}"
        mailer.send_invite_email(
            to_email=inv.email,
            invite_url=invite_url,
            workspace_name=auth.tenant.name if auth.tenant else "Workspace",
            inviter_name=auth.user.display_name or auth.user.email if auth.user else "Workspace Admin",
        )
    except Exception:
        pass
    return {"resent": True, "id": inv.id, "expires_at": inv.expires_at.isoformat()}
