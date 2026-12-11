"""
backend/auth/dependencies.py — FastAPI dependencies for authentication, RBAC, and CSRF.

Extracts session from cookie or Authorization header.
Resolves User, Tenant, and Membership role.
Enforces owner, admin, member, viewer, and platform_admin permissions.
"""

from dataclasses import dataclass
from typing import Callable, List, Optional
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

import config
from db import get_db, Membership, SessionRecord, Tenant, User
from auth.session import get_session_by_raw_token, hash_token


@dataclass
class AuthContext:
    user: User
    tenant: Optional[Tenant]
    membership: Optional[Membership]
    role: Optional[str]
    session: SessionRecord

    @property
    def tenant_id(self) -> Optional[int]:
        if self.tenant:
            return self.tenant.id
        if self.session and self.session.tenant_id:
            return self.session.tenant_id
        return None

    @property
    def user_id(self) -> Optional[int]:
        return self.user.id if self.user else None

    @property
    def is_platform_admin(self) -> bool:
        return bool(self.user and self.user.is_platform_admin)

    @property
    def is_owner(self) -> bool:
        return self.role == "owner" or self.is_platform_admin

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin") or self.is_platform_admin


def get_token_from_request(
    request: Request,
    ragify_session: Optional[str] = Cookie(default=None),
    locus_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Optional[str]:
    """Extract raw session token from cookie or Authorization Bearer header."""
    cookie_val = request.cookies.get(config.RAGIFY_SESSION_COOKIE_NAME) or ragify_session or locus_session
    if cookie_val:
        return cookie_val
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
    x_tenant_id: Optional[str] = Header(default=None),
    ragify_session: Optional[str] = Cookie(default=None),
    locus_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
) -> AuthContext:
    """
    Authenticate request via session token.
    Loads User, Tenant, and Membership context.
    Raises 401 if unauthenticated or session expired; 403 if account disabled.
    """
    session_cookie = request.cookies.get(config.RAGIFY_SESSION_COOKIE_NAME) or ragify_session or locus_session
    raw_token = get_token_from_request(request, ragify_session, locus_session, authorization)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Missing session cookie or Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session_rec = get_session_by_raw_token(db, raw_token)
    if not session_rec:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == session_rec.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")

    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account has been disabled.")

    # CSRF check for state-changing requests authenticated via cookie
    if session_cookie and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # Exempt public auth routes from CSRF
        path = request.url.path
        is_exempt = any(
            path.endswith(p)
            for p in (
                "/auth/login",
                "/auth/signup",
                "/auth/verify-email",
                "/auth/forgot-password",
                "/auth/reset-password",
                "/auth/accept-invite",
            )
        )
        if not is_exempt:
            csrf_header = (
                request.headers.get("X-Ragify-CSRF")
                or request.headers.get("x-ragify-csrf")
                or request.headers.get("X-Locus-CSRF")
                or request.headers.get("x-locus-csrf")
            )
            if not csrf_header or hash_token(csrf_header) != session_rec.csrf_token_hash:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid or missing CSRF token (X-Ragify-CSRF header).",
                )

    # Determine tenant context
    tenant: Optional[Tenant] = None
    membership: Optional[Membership] = None
    target_tenant_id: Optional[int] = None

    if x_tenant_id and x_tenant_id.isdigit():
        target_tenant_id = int(x_tenant_id)
    elif session_rec.tenant_id:
        target_tenant_id = session_rec.tenant_id

    if target_tenant_id:
        tenant = db.query(Tenant).filter(Tenant.id == target_tenant_id).first()
        membership = (
            db.query(Membership)
            .filter(
                Membership.user_id == user.id,
                Membership.tenant_id == target_tenant_id,
            )
            .first()
        )
        if not tenant or (not membership and not user.is_platform_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have membership access to the requested workspace.",
            )
    else:
        # Fall back to user's first available membership
        membership = (
            db.query(Membership)
            .filter(Membership.user_id == user.id)
            .order_by(Membership.id.asc())
            .first()
        )
        if membership:
            tenant = db.query(Tenant).filter(Tenant.id == membership.tenant_id).first()

    if tenant and getattr(tenant, "status", "active") != "active" and not user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This workspace has been suspended.",
        )

    role = membership.role if membership else None

    # Attach tenant_id to session record only after verified membership
    if tenant and membership and not session_rec.tenant_id:
        session_rec.tenant_id = tenant.id
        db.commit()

    # Enforce PostgreSQL Row-Level Security tenant context
    from db import set_tenant_context
    set_tenant_context(db, tenant.id if tenant else -1)

    return AuthContext(
        user=user,
        tenant=tenant,
        membership=membership,
        role=role,
        session=session_rec,
    )


def require_tenant(auth: "AuthContext") -> int:
    """
    Return the authenticated request's tenant id, or refuse with 403.

    Replaces the former `auth.tenant_id or 1` fallback, which bound users without any
    workspace membership to tenant 1 (the default workspace).
    """
    tid = auth.tenant_id if auth is not None else None
    if not tid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No workspace selected. Join or select a workspace to continue.",
        )
    return int(tid)


def require_role(allowed_roles: List[str]) -> Callable:
    """
    Dependency factory: ensures current user has one of allowed_roles in the current tenant,
    or is a platform admin.
    """
    def _role_checker(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if auth.is_platform_admin:
            return auth
        if not auth.role or auth.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of roles: {', '.join(allowed_roles)} (current role: {auth.role or 'none'}).",
            )
        return auth

    return _role_checker


def require_platform_admin(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
    """Ensures the caller is a platform administrator."""
    if not auth.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges required.",
        )
    return auth
