"""
routers/tenants.py — Tenant membership, invitation, and workspace lifecycle endpoints.

Endpoints:
- GET    /tenants/{tenant_id}/members
- GET    /tenants/{tenant_id}/invites
- POST   /tenants/{tenant_id}/invites
- DELETE /tenants/{tenant_id}
"""

from datetime import datetime, timedelta
import secrets
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

import config
from db import get_db, EmailToken, Membership, Tenant, User, TenantWebhook, set_tenant_context
from auth.audit import log_auth_event
from auth.dependencies import AuthContext, get_current_auth, require_role
from auth.mailer import get_mailer
from auth.session import clear_auth_cookies, hash_token, revoke_all_user_sessions

router = APIRouter(prefix="/tenants", tags=["tenants"])


class TenantInviteRequest(BaseModel):
    email: EmailStr
    role: str = "member"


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
