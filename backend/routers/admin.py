"""
routers/admin.py — Platform Administrator API (/admin/*).

All endpoints require `require_platform_admin` (`User.is_platform_admin == True`).
Tenant-scoped tables have FORCE ROW LEVEL SECURITY keyed by `locus.tenant_id`,
so cross-tenant aggregations iterate active tenants with `set_tenant_context(db, tid)`.
"""

from collections import defaultdict
from datetime import datetime, timedelta
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text as _sqla_text
from sqlalchemy.orm import Session

import config
import storage
from auth.dependencies import AuthContext, require_platform_admin
from db import (
    ApiKey,
    Assistant,
    AssistantSpace,
    AuthEvent,
    Chunk,
    Connector,
    ConnectorAudit,
    DoctorReport,
    Document,
    EvalRun,
    IndexRun,
    Membership,
    MfaTotp,
    QueryFeedback,
    QueryRecord,
    RateLimitEvent,
    SessionRecord,
    Source,
    Space,
    SyncRun,
    Tenant,
    TenantKey,
    TenantWebhook,
    User,
    get_db,
    set_tenant_context,
)

router = APIRouter(prefix="/admin", tags=["Platform Admin"])


# ── Helpers ───────────────────────────────────────────────────────────────────

def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() + "Z" if dt else None


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "tenant"


def _extract_total_latency(latency_ms: Any) -> Optional[float]:
    if not isinstance(latency_ms, dict):
        return None
    for key in ("total_ms", "total", "e2e_ms"):
        val = latency_ms.get(key)
        if isinstance(val, (int, float)):
            return float(val)
    numeric = [float(v) for v in latency_ms.values() if isinstance(v, (int, float))]
    return sum(numeric) if numeric else None


def _date_buckets(days: int) -> List[str]:
    today = datetime.utcnow().date()
    return [(today - timedelta(days=offset)).isoformat() for offset in range(days - 1, -1, -1)]


def _iter_tenants(db: Session, tenant_id: Optional[int] = None) -> List[Tenant]:
    q = db.query(Tenant)
    if tenant_id is not None:
        q = q.filter(Tenant.id == tenant_id)
    return q.order_by(Tenant.id.asc()).all()


# ── Schemas ───────────────────────────────────────────────────────────────────

class AdminTenantCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    plan: str = "free"
    limits: Optional[Dict[str, Any]] = None


class AdminTenantPatch(BaseModel):
    name: Optional[str] = None
    plan: Optional[str] = None
    status: Optional[str] = None
    limits: Optional[Dict[str, Any]] = None


class AdminUserPatch(BaseModel):
    status: Optional[str] = None
    is_platform_admin: Optional[bool] = None
    display_name: Optional[str] = None


# ── 1. Overview & Telemetry ───────────────────────────────────────────────────

@router.get("/overview", summary="Platform-wide KPIs and telemetry graphs")
def admin_overview(
    days: int = Query(30, ge=7, le=90),
    tenant_id: Optional[int] = Query(None),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    since = now - timedelta(days=days)
    since_24h = now - timedelta(hours=24)
    buckets = _date_buckets(days)

    tenants = _iter_tenants(db, tenant_id=tenant_id)
    all_tenants_count = db.query(Tenant).count()
    active_tenants_count = db.query(Tenant).filter(Tenant.status == "active").count()
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.status == "active").count()

    total_sources = 0
    total_documents = 0
    total_chunks = 0
    total_queries = 0
    queries_24h = 0
    refusals = 0
    llm_errors = 0
    total_assistants = 0
    total_connectors = 0
    fb_up = 0
    fb_down = 0
    latencies: List[float] = []
    recent_alerts: List[Dict[str, Any]] = []
    top_tenants: List[Dict[str, Any]] = []
    all_tenants_meta = [{"id": t.id, "name": t.name} for t in db.query(Tenant).order_by(Tenant.id.asc()).all()]

    q_daily = defaultdict(lambda: {"queries": 0, "refusals": 0, "lat_sum": 0.0, "lat_n": 0})
    ing_daily = defaultdict(lambda: {"sources": 0, "documents": 0})
    fb_daily = defaultdict(lambda: {"up": 0, "down": 0})
    route_counts = defaultdict(int)

    try:
        for t in tenants:
            set_tenant_context(db, t.id)
            sources = db.query(Source).all()
            total_sources += len(sources)
            for s in sources:
                if s.created_at and s.created_at >= since:
                    ing_daily[s.created_at.date().isoformat()]["sources"] += 1

            docs = db.query(Document.id, Document.fetched_at).all()
            total_documents += len(docs)
            for _, fetched_at in docs:
                if fetched_at and fetched_at >= since:
                    ing_daily[fetched_at.date().isoformat()]["documents"] += 1

            total_chunks += db.query(Chunk).count()
            total_assistants += db.query(Assistant).count()
            total_connectors += db.query(Connector).count()

            queries = db.query(QueryRecord).all()
            total_queries += len(queries)
            for q in queries:
                is_refusal = q.status in ("insufficient_evidence", "llm_error") or q.answer_type == "insufficient_evidence"
                if q.status == "llm_error":
                    llm_errors += 1
                if is_refusal:
                    refusals += 1
                if q.created_at and q.created_at >= since_24h:
                    queries_24h += 1
                route_counts[q.route or "semantic"] += 1
                lat = _extract_total_latency(q.latency_ms)
                if lat is not None:
                    latencies.append(lat)
                if q.created_at and q.created_at >= since:
                    day_key = q.created_at.date().isoformat()
                    q_daily[day_key]["queries"] += 1
                    if is_refusal:
                        q_daily[day_key]["refusals"] += 1
                    if lat is not None:
                        q_daily[day_key]["lat_sum"] += lat
                        q_daily[day_key]["lat_n"] += 1

            for ir in db.query(IndexRun).filter(IndexRun.status == "failed").order_by(IndexRun.id.desc()).limit(5).all():
                recent_alerts.append({
                    "type": "index_failed",
                    "tenant_name": t.name,
                    "message": f"IndexRun #{ir.id} (source #{ir.source_id}) failed: {(ir.error or 'Unknown error')[:100]}",
                    "ts": _iso(ir.created_at),
                    "href": "/knowledge",
                })
            for sr in db.query(SyncRun).filter(SyncRun.status == "failed").order_by(SyncRun.id.desc()).limit(5).all():
                recent_alerts.append({
                    "type": "sync_failed",
                    "tenant_name": t.name,
                    "message": f"Connector #{sr.connector_id} sync failed: {(sr.error or 'Unknown error')[:100]}",
                    "ts": _iso(sr.started_at),
                    "href": "/connectors",
                })

            top_tenants.append({
                "id": t.id,
                "name": t.name,
                "plan": t.plan,
                "status": t.status,
                "sources": len(sources),
                "documents": len(docs),
                "queries": len(queries),
            })

            feedbacks = db.query(QueryFeedback).all()
            for fb in feedbacks:
                if fb.rating == "up":
                    fb_up += 1
                elif fb.rating == "down":
                    fb_down += 1
                if fb.created_at and fb.created_at >= since:
                    day_key = fb.created_at.date().isoformat()
                    if fb.rating in ("up", "down"):
                        fb_daily[day_key][fb.rating] += 1
    finally:
        set_tenant_context(db, auth.tenant_id)

    fb_total = fb_up + fb_down
    sorted_lats = sorted(latencies)
    p95_lat = sorted_lats[min(len(sorted_lats) - 1, int(len(sorted_lats) * 0.95))] if sorted_lats else 0.0
    recent_alerts.sort(key=lambda x: x.get("ts") or "", reverse=True)
    top_tenants.sort(key=lambda x: x["queries"], reverse=True)

    return {
        "kpis": {
            "total_tenants": all_tenants_count,
            "active_tenants": active_tenants_count,
            "total_users": total_users,
            "active_users": active_users,
            "total_sources": total_sources,
            "total_documents": total_documents,
            "total_chunks": total_chunks,
            "total_queries": total_queries,
            "queries_24h": queries_24h,
            "refusal_rate": round((refusals / total_queries) * 100, 1) if total_queries else 0.0,
            "llm_errors": llm_errors,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
            "p95_latency_ms": round(p95_lat, 1),
            "csat_rate": round((fb_up / fb_total) * 100, 1) if fb_total else 100.0,
            "total_assistants": total_assistants,
            "total_connectors": total_connectors,
        },
        "tenants_filter": all_tenants_meta,
        "top_tenants": top_tenants[:8],
        "recent_alerts": recent_alerts[:8],
        "queries_timeseries": [
            {
                "date": d,
                "queries": q_daily[d]["queries"],
                "refusals": q_daily[d]["refusals"],
                "avg_latency_ms": round(q_daily[d]["lat_sum"] / q_daily[d]["lat_n"], 1) if q_daily[d]["lat_n"] else 0.0,
            }
            for d in buckets
        ],
        "route_distribution": [
            {"route": k, "count": v} for k, v in sorted(route_counts.items(), key=lambda kv: -kv[1])
        ],
        "ingestion_timeseries": [
            {"date": d, "sources": ing_daily[d]["sources"], "documents": ing_daily[d]["documents"]}
            for d in buckets
        ],
        "feedback_timeseries": [
            {"date": d, "up": fb_daily[d]["up"], "down": fb_daily[d]["down"]}
            for d in buckets
        ],
    }


# ── 2. Tenants & Quotas ───────────────────────────────────────────────────────

@router.get("/tenants", summary="List all tenants with usage counts")
def list_tenants(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Tenant)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Tenant.name.ilike(like)) | (Tenant.slug.ilike(like)))
    if status_filter:
        q = q.filter(Tenant.status == status_filter)
    tenants = q.order_by(Tenant.id.asc()).all()

    items = []
    try:
        for t in tenants:
            member_count = db.query(Membership).filter(Membership.tenant_id == t.id).count()
            set_tenant_context(db, t.id)
            sources_count = db.query(Source).count()
            docs_count = db.query(Document).count()
            assistants_count = db.query(Assistant).count()
            spaces_count = db.query(Space).count()
            queries_count = db.query(QueryRecord).count()
            items.append({
                "id": t.id,
                "name": t.name,
                "slug": t.slug,
                "plan": t.plan,
                "status": t.status,
                "limits": t.limits or {},
                "created_at": _iso(t.created_at),
                "usage": {
                    "users": member_count,
                    "sources": sources_count,
                    "documents": docs_count,
                    "assistants": assistants_count,
                    "spaces": spaces_count,
                    "queries": queries_count,
                },
            })
    finally:
        set_tenant_context(db, auth.tenant_id)

    return {"tenants": items, "total": len(items)}


@router.post("/tenants", status_code=status.HTTP_201_CREATED, summary="Create a new tenant")
def create_tenant(
    body: AdminTenantCreate,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    slug = _slugify(body.slug or body.name)
    if db.query(Tenant).filter(Tenant.slug == slug).first():
        raise HTTPException(status_code=409, detail=f"Tenant slug '{slug}' already exists.")
    default_limits = {"max_users": 10, "max_assistants": 5, "max_spaces": 10, "max_documents": 1000}
    tenant = Tenant(
        name=body.name.strip(),
        slug=slug,
        plan=body.plan.strip() or "free",
        status="active",
        limits=body.limits if body.limits is not None else default_limits,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "plan": tenant.plan,
        "status": tenant.status,
        "limits": tenant.limits,
        "created_at": _iso(tenant.created_at),
    }


@router.get("/tenants/{tenant_id}", summary="Get tenant deep-dive")
def get_tenant_detail(
    tenant_id: int,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    t = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tenant not found.")

    memberships = (
        db.query(Membership, User)
        .join(User, Membership.user_id == User.id)
        .filter(Membership.tenant_id == tenant_id)
        .all()
    )
    members = [
        {
            "user_id": u.id,
            "email": u.email,
            "display_name": u.display_name,
            "role": m.role,
            "status": u.status,
            "created_at": _iso(m.created_at),
        }
        for m, u in memberships
    ]

    try:
        set_tenant_context(db, t.id)
        spaces = [{"id": s.id, "name": s.name, "slug": s.slug, "created_at": _iso(s.created_at)} for s in db.query(Space).all()]
        assistants = [
            {"id": a.id, "name": a.name, "slug": a.slug, "model": a.model, "is_public": a.is_public}
            for a in db.query(Assistant).all()
        ]
        sources_count = db.query(Source).count()
        sources = [
            {"id": s.id, "name": s.name, "source_type": s.source_type, "created_at": _iso(s.created_at)}
            for s in db.query(Source).order_by(Source.id.desc()).limit(25).all()
        ]
        docs_count = db.query(Document).count()
        chunks_count = db.query(Chunk).count()
        queries_count = db.query(QueryRecord).count()
    finally:
        set_tenant_context(db, auth.tenant_id)

    return {
        "tenant": {
            "id": t.id,
            "name": t.name,
            "slug": t.slug,
            "plan": t.plan,
            "status": t.status,
            "limits": t.limits or {},
            "created_at": _iso(t.created_at),
        },
        "usage": {
            "users": len(members),
            "spaces": len(spaces),
            "assistants": len(assistants),
            "sources": sources_count,
            "documents": docs_count,
            "chunks": chunks_count,
            "queries": queries_count,
        },
        "members": members,
        "spaces": spaces,
        "assistants": assistants,
        "sources": sources,
    }


@router.patch("/tenants/{tenant_id}", summary="Update tenant plan, status, or limits")
def patch_tenant(
    tenant_id: int,
    body: AdminTenantPatch,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    t = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    if body.name is not None:
        t.name = body.name.strip()
    if body.plan is not None:
        t.plan = body.plan.strip()
    if body.status is not None:
        if body.status not in ("active", "suspended"):
            raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'.")
        t.status = body.status
    if body.limits is not None:
        t.limits = body.limits
    db.commit()
    db.refresh(t)
    return {
        "id": t.id,
        "name": t.name,
        "slug": t.slug,
        "plan": t.plan,
        "status": t.status,
        "limits": t.limits or {},
    }


@router.delete("/tenants/{tenant_id}", summary="Delete a tenant (cannot delete Default Workspace id=1)")
def delete_tenant(
    tenant_id: int,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    if tenant_id == 1:
        raise HTTPException(status_code=400, detail="Cannot delete Default Workspace (id=1).")
    t = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    db.delete(t)
    db.commit()
    return {"status": "deleted", "tenant_id": tenant_id}


# ── 3. Users & Access ─────────────────────────────────────────────────────────

@router.get("/users", summary="List all users across tenants")
def list_users(
    search: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((User.email.ilike(like)) | (User.display_name.ilike(like)))
    users = q.order_by(User.id.asc()).offset(offset).limit(limit).all()

    mfa_set = {r[0] for r in db.query(MfaTotp.user_id).filter(MfaTotp.confirmed_at.isnot(None)).all()}
    now = datetime.utcnow()
    active_sessions = (
        db.query(SessionRecord.user_id)
        .filter(SessionRecord.revoked_at.is_(None), SessionRecord.expires_at > now)
        .all()
    )
    session_counts = defaultdict(int)
    for (uid,) in active_sessions:
        session_counts[uid] += 1

    memberships = (
        db.query(Membership, Tenant.name)
        .join(Tenant, Membership.tenant_id == Tenant.id)
        .all()
    )
    user_tenants = defaultdict(list)
    for m, tname in memberships:
        user_tenants[m.user_id].append({"tenant_id": m.tenant_id, "tenant_name": tname, "role": m.role})

    buckets = _date_buckets(30)
    signup_daily = defaultdict(int)
    since = now - timedelta(days=30)
    for u in users:
        if u.created_at and u.created_at >= since:
            signup_daily[u.created_at.date().isoformat()] += 1

    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "display_name": u.display_name,
                "status": u.status,
                "is_platform_admin": bool(u.is_platform_admin),
                "email_verified": u.email_verified_at is not None,
                "mfa_enabled": u.id in mfa_set,
                "active_sessions": session_counts[u.id],
                "tenants": user_tenants[u.id],
                "last_login_at": _iso(u.last_login_at),
                "created_at": _iso(u.created_at),
            }
            for u in users
        ],
        "signups_timeseries": [{"date": d, "signups": signup_daily[d]} for d in buckets],
    }


@router.patch("/users/{user_id}", summary="Update user status or platform admin flag")
def patch_user(
    user_id: int,
    body: AdminUserPatch,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    if body.status is not None:
        if body.status not in ("active", "suspended"):
            raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'.")
        if u.id == auth.user.id and body.status == "suspended":
            raise HTTPException(status_code=400, detail="Cannot suspend your own account.")
        u.status = body.status
    if body.is_platform_admin is not None:
        if u.id == auth.user.id and not body.is_platform_admin:
            raise HTTPException(status_code=400, detail="Cannot remove your own platform admin role.")
        u.is_platform_admin = body.is_platform_admin
    if body.display_name is not None:
        u.display_name = body.display_name.strip()
    db.commit()
    db.refresh(u)
    return {
        "id": u.id,
        "email": u.email,
        "display_name": u.display_name,
        "status": u.status,
        "is_platform_admin": bool(u.is_platform_admin),
    }


@router.delete("/users/{user_id}/sessions", summary="Revoke all active sessions for a user")
def revoke_user_sessions(
    user_id: int,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    updated = (
        db.query(SessionRecord)
        .filter(SessionRecord.user_id == user_id, SessionRecord.revoked_at.is_(None))
        .update({"revoked_at": now})
    )
    db.commit()
    return {"revoked": updated, "user_id": user_id}


# ── 4. Assistants, Spaces & API Keys ──────────────────────────────────────────

@router.get("/assistants", summary="Global assistants, spaces, and API keys inventory")
def list_assistants_and_keys(
    tenant_id: Optional[int] = Query(None),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    tenants = {t.id: t.name for t in _iter_tenants(db, tenant_id=tenant_id)}
    assistants_out = []
    spaces_out = []
    keys_out = []
    traffic_by_tenant = []

    try:
        for tid, tname in tenants.items():
            set_tenant_context(db, tid)
            a_rows = db.query(Assistant).all()
            s_rows = db.query(Space).all()
            k_rows = db.query(ApiKey).all()
            as_links = db.query(AssistantSpace).all()
            q_count = db.query(QueryRecord).filter(QueryRecord.assistant_id.isnot(None)).count()
            traffic_by_tenant.append({"tenant": tname, "assistants": len(a_rows), "queries": q_count})

            space_name_map = {s.id: s.name for s in s_rows}
            asst_name_map = {a.id: a.name for a in a_rows}
            asst_spaces_map: dict = {}
            for link in as_links:
                if link.space_id in space_name_map:
                    asst_spaces_map.setdefault(link.assistant_id, []).append(space_name_map[link.space_id])

            for a in a_rows:
                raw_utc = getattr(a, "user_token_config", None) or {}
                llm_cfg = (
                    raw_utc.get("llm_config")
                    if isinstance(raw_utc, dict) and isinstance(raw_utc.get("llm_config"), dict)
                    else {}
                )
                assistants_out.append({
                    "id": a.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "name": a.name,
                    "slug": a.slug,
                    "model": a.model,
                    "llm_provider": llm_cfg.get("provider") or "platform",
                    "strategy": a.strategy,
                    "is_public": a.is_public,
                    "allow_diagrams": bool(getattr(a, "allow_diagrams", True)),
                    "strict_citations": bool(getattr(a, "strict_citations", True)),
                    "space_names": asst_spaces_map.get(a.id, []),
                    "rate_limit_rpm": a.rate_limit_rpm,
                    "rate_limit_rpd": a.rate_limit_rpd,
                    "created_at": _iso(a.created_at),
                })
            for s in s_rows:
                spaces_out.append({
                    "id": s.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "name": s.name,
                    "slug": s.slug,
                    "created_at": _iso(s.created_at),
                })
            for k in k_rows:
                k_space_ids = k.allowed_space_ids if isinstance(k.allowed_space_ids, list) else []
                k_persona = k.persona_config if isinstance(k.persona_config, dict) else {}
                keys_out.append({
                    "id": k.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "name": k.name,
                    "kind": k.kind,
                    "key_prefix": k.key_prefix,
                    "allowed_space_ids": k_space_ids,
                    "allowed_space_names": [space_name_map[sid] for sid in k_space_ids if sid in space_name_map],
                    "default_assistant_id": k.default_assistant_id,
                    "default_assistant_name": asst_name_map.get(k.default_assistant_id) if k.default_assistant_id else None,
                    "persona_config": k_persona,
                    "rate_limit_rpm": k.rate_limit_rpm,
                    "revoked_at": _iso(k.revoked_at),
                    "last_used_at": _iso(k.last_used_at),
                    "created_at": _iso(k.created_at),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    return {
        "assistants": assistants_out,
        "spaces": spaces_out,
        "api_keys": keys_out,
        "traffic_by_tenant": traffic_by_tenant,
    }


@router.delete("/api-keys/{key_id}", summary="Revoke any API key across tenants")
def admin_revoke_api_key(
    key_id: int,
    tenant_id: int = Query(...),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    try:
        set_tenant_context(db, tenant_id)
        key = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.tenant_id == tenant_id).first()
        if not key:
            raise HTTPException(status_code=404, detail="API key not found.")
        key.revoked_at = datetime.utcnow()
        db.commit()
    finally:
        set_tenant_context(db, auth.tenant_id)
    return {"status": "revoked", "key_id": key_id}


# ── 5. Knowledge & Indexing Monitor ───────────────────────────────────────────

@router.get("/knowledge", summary="Cross-tenant sources, documents, and index runs")
def admin_knowledge(
    tenant_id: Optional[int] = Query(None),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    tenants = {t.id: t.name for t in _iter_tenants(db, tenant_id=tenant_id)}
    sources_out = []
    runs_out = []
    format_counts = defaultdict(int)
    run_status_counts = defaultdict(int)

    try:
        for tid, tname in tenants.items():
            set_tenant_context(db, tid)
            for s in db.query(Source).order_by(Source.id.desc()).limit(100).all():
                doc_cnt = db.query(Document).filter(Document.source_id == s.id).count()
                chunk_cnt = db.query(Chunk).filter(Chunk.source_id == s.id).count()
                format_counts[s.source_type] += 1
                sources_out.append({
                    "id": s.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "name": s.name,
                    "source_type": s.source_type,
                    "documents": doc_cnt,
                    "chunks": chunk_cnt,
                    "created_at": _iso(s.created_at),
                })

            for r in db.query(IndexRun).order_by(IndexRun.id.desc()).limit(100).all():
                run_status_counts[r.status] += 1
                runs_out.append({
                    "id": r.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "source_id": r.source_id,
                    "embed_model": r.embed_model,
                    "chunk_count": r.chunk_count,
                    "status": r.status,
                    "error": r.error,
                    "created_at": _iso(r.created_at),
                    "finished_at": _iso(r.finished_at),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    runs_out.sort(key=lambda x: x["created_at"] or "", reverse=True)
    return {
        "sources": sources_out[:100],
        "index_runs": runs_out[:100],
        "format_breakdown": [{"format": k, "count": v} for k, v in format_counts.items()],
        "run_status_breakdown": [{"status": k, "count": v} for k, v in run_status_counts.items()],
    }


# ── 6. Queries, Feedback & Quality ────────────────────────────────────────────

@router.get("/queries", summary="Cross-tenant query logs, feedback, eval runs, and doctor reports")
def admin_queries(
    tenant_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=10, le=200),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    tenants = {t.id: t.name for t in _iter_tenants(db, tenant_id=tenant_id)}
    queries_out = []
    feedback_out = []
    eval_out = []
    doctor_out = []
    answer_types = defaultdict(int)

    try:
        for tid, tname in tenants.items():
            set_tenant_context(db, tid)
            for q in db.query(QueryRecord).order_by(QueryRecord.id.desc()).limit(limit).all():
                answer_types[q.answer_type or q.status] += 1
                queries_out.append({
                    "id": q.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "question": q.question,
                    "route": q.route or "semantic",
                    "strategy": q.strategy,
                    "answer_type": q.answer_type,
                    "status": q.status,
                    "latency_ms": _extract_total_latency(q.latency_ms),
                    "created_at": _iso(q.created_at),
                })

            for fb in db.query(QueryFeedback).order_by(QueryFeedback.id.desc()).limit(50).all():
                feedback_out.append({
                    "id": fb.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "query_id": fb.query_id,
                    "rating": fb.rating,
                    "reason": fb.reason,
                    "comment": fb.comment,
                    "created_at": _iso(fb.created_at),
                })

            for er in db.query(EvalRun).order_by(EvalRun.id.desc()).limit(25).all():
                eval_out.append({
                    "id": er.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "suite_id": er.suite_id,
                    "strategy": er.strategy,
                    "status": er.status,
                    "created_at": _iso(er.created_at),
                })

            for dr in db.query(DoctorReport).order_by(DoctorReport.id.desc()).limit(25).all():
                doctor_out.append({
                    "id": dr.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "eval_run_id": dr.eval_run_id,
                    "created_at": _iso(dr.created_at),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    queries_out.sort(key=lambda x: x["created_at"] or "", reverse=True)
    feedback_out.sort(key=lambda x: x["created_at"] or "", reverse=True)
    return {
        "queries": queries_out[:limit],
        "feedback": feedback_out[:50],
        "eval_runs": eval_out[:25],
        "doctor_reports": doctor_out[:25],
        "answer_type_breakdown": [{"type": k, "count": v} for k, v in answer_types.items()],
    }


# ── 7. Connectors & Syncs ─────────────────────────────────────────────────────

@router.get("/connectors", summary="Platform-wide connectors, sync runs, and vault keys")
def admin_connectors(
    tenant_id: Optional[int] = Query(None),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    tenants = {t.id: t.name for t in _iter_tenants(db, tenant_id=tenant_id)}
    connectors_out = []
    syncs_out = []
    keys_out = []
    buckets = _date_buckets(14)
    since = datetime.utcnow() - timedelta(days=14)
    sync_daily = defaultdict(lambda: {"success": 0, "failed": 0})

    try:
        for tid, tname in tenants.items():
            set_tenant_context(db, tid)
            for c in db.query(Connector).all():
                connectors_out.append({
                    "id": c.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "name": c.name,
                    "type": c.type,
                    "status": c.status,
                    "schedule": c.schedule,
                    "key_id": c.key_id,
                    "last_sync_at": _iso(c.last_sync_at),
                })
            for sr in db.query(SyncRun).order_by(SyncRun.id.desc()).limit(50).all():
                if sr.started_at and sr.started_at >= since:
                    day_key = sr.started_at.date().isoformat()
                    if sr.status == "success":
                        sync_daily[day_key]["success"] += 1
                    elif sr.status == "failed":
                        sync_daily[day_key]["failed"] += 1
                syncs_out.append({
                    "id": sr.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "connector_id": sr.connector_id,
                    "status": sr.status,
                    "stats": sr.stats,
                    "error": sr.error,
                    "started_at": _iso(sr.started_at),
                    "finished_at": _iso(sr.finished_at),
                })
            for tk in db.query(TenantKey).all():
                keys_out.append({
                    "id": tk.id,
                    "tenant_id": tid,
                    "tenant_name": tname,
                    "master_key_id": tk.master_key_id,
                    "created_at": _iso(tk.created_at),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    syncs_out.sort(key=lambda x: x["started_at"] or "", reverse=True)
    return {
        "connectors": connectors_out,
        "sync_runs": syncs_out[:50],
        "tenant_keys": keys_out,
        "sync_timeseries": [
            {"date": d, "success": sync_daily[d]["success"], "failed": sync_daily[d]["failed"]}
            for d in buckets
        ],
    }


# ── 8. Security & Audit Logs ──────────────────────────────────────────────────

@router.get("/audit", summary="Auth events, rate limits, connector audit, and active sessions")
def admin_audit(
    limit: int = Query(100, ge=20, le=300),
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    since = now - timedelta(days=14)
    buckets = _date_buckets(14)

    events = db.query(AuthEvent).order_by(AuthEvent.id.desc()).limit(limit).all()
    rate_limits = db.query(RateLimitEvent).order_by(RateLimitEvent.id.desc()).limit(50).all()
    sessions = (
        db.query(SessionRecord, User.email)
        .join(User, SessionRecord.user_id == User.id)
        .filter(SessionRecord.revoked_at.is_(None), SessionRecord.expires_at > now)
        .order_by(SessionRecord.last_seen_at.desc())
        .limit(50)
        .all()
    )

    sec_daily = defaultdict(lambda: {"logins": 0, "failures": 0})
    for ev in events:
        if ev.ts and ev.ts >= since:
            d = ev.ts.date().isoformat()
            if "fail" in ev.event or "lock" in ev.event:
                sec_daily[d]["failures"] += 1
            elif "login" in ev.event:
                sec_daily[d]["logins"] += 1

    connector_audits = []
    try:
        for t in _iter_tenants(db):
            set_tenant_context(db, t.id)
            for ca in db.query(ConnectorAudit).order_by(ConnectorAudit.id.desc()).limit(25).all():
                connector_audits.append({
                    "id": ca.id,
                    "tenant_id": t.id,
                    "tenant_name": t.name,
                    "connector_id": ca.connector_id,
                    "event": ca.event,
                    "ts": _iso(ca.ts),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    return {
        "auth_events": [
            {
                "id": e.id,
                "ts": _iso(e.ts),
                "tenant_id": e.tenant_id,
                "user_id": e.user_id,
                "event": e.event,
                "ip": e.ip,
                "details": e.details or {},
            }
            for e in events
        ],
        "rate_limit_events": [
            {
                "id": rl.id,
                "bucket_key": rl.bucket_key,
                "window_minute": _iso(rl.window_minute),
                "request_count": rl.request_count,
            }
            for rl in rate_limits
        ],
        "connector_audits": connector_audits[:50],
        "active_sessions": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "user_email": email,
                "tenant_id": s.tenant_id,
                "ip": s.ip,
                "last_seen_at": _iso(s.last_seen_at),
                "expires_at": _iso(s.expires_at),
            }
            for s, email in sessions
        ],
        "security_timeseries": [
            {"date": d, "logins": sec_daily[d]["logins"], "failures": sec_daily[d]["failures"]}
            for d in buckets
        ],
    }


# ── 9. System Health & Runtime Diagnostics ────────────────────────────────────

@router.get("/system", summary="Database, pgvector, Supabase Storage, webhooks, and runtime config")
def admin_system(
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    db_ok = False
    pgvector_ok = False
    pg_version = None
    try:
        db.execute(_sqla_text("SELECT 1"))
        db_ok = True
        pg_version = db.execute(_sqla_text("SELECT version()")).scalar()
        pgvector_ok = bool(
            db.execute(_sqla_text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar()
        )
    except Exception:
        pass

    bucket_ok = False
    bucket_info: Dict[str, Any] = {"configured": storage.is_supabase_storage_configured(), "bucket": config.SUPABASE_BUCKET}
    if storage.is_supabase_storage_configured():
        try:
            import httpx
            resp = httpx.get(
                f"{config.SUPABASE_URL}/storage/v1/bucket/{config.SUPABASE_BUCKET}",
                headers=storage._auth_headers(),
                timeout=8.0,
            )
            bucket_ok = resp.status_code == 200
            bucket_info["status_code"] = resp.status_code
        except Exception as exc:
            bucket_info["error"] = str(exc)

    webhooks_out = []
    try:
        for t in _iter_tenants(db):
            set_tenant_context(db, t.id)
            for wh in db.query(TenantWebhook).all():
                webhooks_out.append({
                    "id": wh.id,
                    "tenant_id": t.id,
                    "tenant_name": t.name,
                    "url": wh.url,
                    "events": wh.events or [],
                    "enabled": wh.enabled,
                    "created_at": _iso(wh.created_at),
                })
    finally:
        set_tenant_context(db, auth.tenant_id)

    return {
        "health": {
            "database": db_ok,
            "pgvector": pgvector_ok,
            "supabase_bucket": bucket_ok,
            "pg_version": pg_version,
        },
        "storage": bucket_info,
        "runtime": {
            "env": config.ENV,
            "is_production": config.IS_PRODUCTION,
            "is_render": config.IS_RENDER,
            "embed_provider": config.EMBED_PROVIDER,
            "embed_model": config.EMBED_MODEL,
            "enable_local_reranker": config.ENABLE_LOCAL_RERANKER,
            "warmup_models": config.WARMUP_MODELS,
            "llm_provider": config.LLM_PROVIDER,
            "gemini_model": config.GEMINI_MODEL,
            "cors_origins": config.CORS_ORIGINS,
        },
        "webhooks": webhooks_out,
    }


class AdminLLMSettingsPatch(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    clear_api_key: bool = False


@router.get("/llm-settings", summary="Get platform Gemini API key status and default model")
def get_admin_llm_settings(
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    from db import PlatformSetting
    db_key = db.query(PlatformSetting).filter(PlatformSetting.key == "gemini_api_key").first()
    db_model = db.query(PlatformSetting).filter(PlatformSetting.key == "gemini_model").first()

    active_key = (config.GEMINI_API_KEY or "").strip()
    hint = f"••••{active_key[-4:]}" if len(active_key) >= 4 else ("Configured" if active_key else None)
    return {
        "has_gemini_api_key": bool(active_key and active_key != "your_gemini_api_key_here"),
        "gemini_api_key_hint": hint,
        "gemini_model": config.GEMINI_MODEL,
        "source": "database" if (db_key or db_model) else "env",
    }


@router.put("/llm-settings", summary="Update platform Gemini API key and default model from Admin Panel")
def update_admin_llm_settings(
    body: AdminLLMSettingsPatch,
    auth: AuthContext = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    from generation.llm import save_platform_llm_settings
    save_platform_llm_settings(
        db=db,
        gemini_api_key=body.gemini_api_key,
        gemini_model=body.gemini_model,
        clear_api_key=body.clear_api_key,
    )
    active_key = (config.GEMINI_API_KEY or "").strip()
    hint = f"••••{active_key[-4:]}" if len(active_key) >= 4 else ("Configured" if active_key else None)
    return {
        "has_gemini_api_key": bool(active_key and active_key != "your_gemini_api_key_here"),
        "gemini_api_key_hint": hint,
        "gemini_model": config.GEMINI_MODEL,
        "status": "updated",
    }
