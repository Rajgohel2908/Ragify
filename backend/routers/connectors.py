"""
backend/routers/connectors.py — External Data Connectors API Router.

Endpoints for managing data connectors, testing reachability, catalog discovery,
and triggering synchronization runs under tenant isolation and RBAC.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from auth.dependencies import AuthContext, get_current_auth, require_role, require_tenant
from db import Connector, ConnectorAudit, get_db, set_tenant_context, SyncRun, Source, Chunk, SourceVersion
from vault.keys import compute_fingerprint, compute_last4, encrypt_secret
from connectors.base import ConnectionTestResult, CatalogDiscoveryResult
from connectors.postgres.connector import PostgresConnector, parse_postgres_connection_string
from connectors.scheduler import trigger_sync

logger = logging.getLogger("locus.routers.connectors")

router = APIRouter(prefix="/connectors", tags=["connectors"])


class ConnectorCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    type: str = "postgres"
    space_id: Optional[int] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    secret: Optional[str] = None  # password / token (write-only)
    connection_string: Optional[str] = None
    schedule: str = "manual"  # 'manual', 'hourly', 'daily'


class ConnectorTestRequest(BaseModel):
    name: Optional[str] = "test"
    type: str = "postgres"
    space_id: Optional[int] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    secret: Optional[str] = None
    connection_string: Optional[str] = None


def _safe_config_error(exc: Exception) -> str:
    """
    Client-facing config error text. Pydantic's str() echoes input values and other
    exceptions may embed the connection string, so only field locations / messages or
    our own fixed ValueError texts are returned.
    """
    from pydantic import ValidationError
    if isinstance(exc, ValidationError):
        parts = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", ()) if x != "__root__")
            parts.append(f"{loc}: {err.get('msg', 'invalid')}" if loc else str(err.get("msg", "invalid")))
        return "; ".join(parts) or "invalid configuration"
    if type(exc) is ValueError:
        msg = str(exc)
        # Never reflect anything that looks like it carries a URL or credentials.
        if "://" in msg or "@" in msg or "password" in msg.lower():
            return "invalid connection settings"
        return msg
    return "invalid connection settings"


def _resolve_config_and_secret(
    config: Dict[str, Any],
    secret: Optional[str],
    connection_string: Optional[str],
) -> tuple[Dict[str, Any], str]:
    merged = dict(config or {})
    resolved_secret = secret or ""

    if connection_string and connection_string.strip():
        parsed = parse_postgres_connection_string(connection_string)
        for k in ("host", "port", "database", "user", "sslmode"):
            if not merged.get(k) and parsed.get(k) is not None:
                merged[k] = parsed[k]
        if not resolved_secret and parsed.get("password"):
            resolved_secret = parsed["password"]

    if not merged.get("selected_tables") and merged.get("tables"):
        merged["selected_tables"] = merged["tables"]

    return merged, resolved_secret


class ConnectorUpdateRequest(BaseModel):
    name: Optional[str] = None
    space_id: Optional[int] = None
    config: Optional[Dict[str, Any]] = None
    secret: Optional[str] = None
    schedule: Optional[str] = None
    status: Optional[str] = None


class ConnectorResponse(BaseModel):
    id: int
    tenant_id: int
    name: str
    type: str
    space_id: Optional[int]
    config: Dict[str, Any]
    secret_fingerprint: str
    key_id: str
    status: str
    schedule: str
    last_sync_at: Optional[str]
    created_at: str

    @classmethod
    def from_orm_model(cls, c: Connector) -> "ConnectorResponse":
        return cls(
            id=c.id,
            tenant_id=c.tenant_id,
            name=c.name,
            type=c.type,
            space_id=c.space_id,
            config=c.config or {},
            secret_fingerprint=c.secret_fingerprint,
            key_id=c.key_id,
            status=c.status,
            schedule=c.schedule,
            last_sync_at=c.last_sync_at.isoformat() if c.last_sync_at else None,
            created_at=c.created_at.isoformat() if c.created_at else "",
        )


@router.get("", response_model=List[ConnectorResponse])
def list_connectors(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """List all connectors for the active tenant."""
    set_tenant_context(db, require_tenant(auth))
    tenant_id = require_tenant(auth)
    connectors = db.query(Connector).filter(
        Connector.tenant_id == tenant_id
    ).order_by(Connector.created_at.desc()).all()
    return [ConnectorResponse.from_orm_model(c) for c in connectors]


@router.post("", response_model=ConnectorResponse, status_code=status.HTTP_201_CREATED)
def create_connector(
    payload: ConnectorCreateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Create a new data connector with credentials encrypted in the vault."""
    tenant_id = require_tenant(auth)
    user_id = auth.user.id if auth.user else None
    set_tenant_context(db, tenant_id)

    if payload.type != "postgres":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported connector type '{payload.type}'. Only 'postgres' is supported.",
        )

    # Validate config schema & optional connection string
    connector_impl = PostgresConnector()
    try:
        resolved_cfg, resolved_secret = _resolve_config_and_secret(
            payload.config, payload.secret, payload.connection_string
        )
        if not resolved_secret:
            raise ValueError("Database password is required.")
        validated_cfg = connector_impl.validate_config(resolved_cfg)
        resolved_cfg = validated_cfg.model_dump()
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid config: {_safe_config_error(e)}")

    # Preliminary DB record to acquire ID
    conn_row = Connector(
        tenant_id=tenant_id,
        name=payload.name,
        type=payload.type,
        space_id=payload.space_id,
        config=resolved_cfg,
        secret_ciphertext=b"",
        secret_nonce=b"",
        key_id="",
        secret_fingerprint="",
        schedule=payload.schedule,
        status="active",
        created_by=user_id,
    )
    db.add(conn_row)
    db.flush()

    # Encrypt secret with AAD bound to tenant_id|connector_id|purpose
    ciphertext, nonce, key_id, fingerprint, _ = encrypt_secret(
        db=db,
        tenant_id=tenant_id,
        connector_id=conn_row.id,
        purpose="db_password",
        plaintext=resolved_secret,
    )

    conn_row.secret_ciphertext = ciphertext
    conn_row.secret_nonce = nonce
    conn_row.key_id = key_id
    conn_row.secret_fingerprint = fingerprint

    # Audit
    audit = ConnectorAudit(
        tenant_id=tenant_id,
        connector_id=conn_row.id,
        event="connector_created",
        actor_user_id=user_id,
        details={"name": payload.name, "type": payload.type},
    )
    db.add(audit)
    db.commit()
    db.refresh(conn_row)

    return ConnectorResponse.from_orm_model(conn_row)


@router.get("/{connector_id}")
def get_connector(
    connector_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Retrieve details and synced table sources for a single connector."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    base = ConnectorResponse.from_orm_model(connector).model_dump()
    linked_sources = (
        db.query(Source)
        .filter(
            Source.tenant_id == tenant_id,
            Source.source_type == "connector",
            Source.name.like(f"{connector.name}: %"),
        )
        .order_by(Source.id.desc())
        .all()
    )
    source_items = []
    for s in linked_sources:
        chunks_count = db.query(Chunk).filter(Chunk.source_id == s.id).count()
        latest_ver = (
            db.query(SourceVersion)
            .filter(SourceVersion.source_id == s.id)
            .order_by(SourceVersion.version_no.desc())
            .first()
        )
        source_items.append({
            "id": s.id,
            "name": s.name,
            "chunks_count": chunks_count,
            "latest_version": latest_ver.version_no if latest_ver else 1,
            "total_rows": (latest_ver.profile or {}).get("total_rows") if latest_ver else None,
        })
    base["sources"] = source_items
    return base


class ConnectorUpdateRequest(BaseModel):
    name: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    secret: Optional[str] = None
    connection_string: Optional[str] = None
    schedule_cron: Optional[str] = None
    enabled: Optional[bool] = None


@router.patch("/{connector_id}", response_model=ConnectorResponse)
def update_connector(
    connector_id: int,
    payload: ConnectorUpdateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Update connector name, config, schedule, enabled state, or credentials."""
    tenant_id = require_tenant(auth)
    user_id = auth.user.id if auth.user else None
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    if payload.name is not None:
        connector.name = payload.name.strip() or connector.name
    if payload.schedule_cron is not None:
        connector.schedule_cron = payload.schedule_cron
    if payload.enabled is not None:
        connector.enabled = payload.enabled

    if payload.config is not None or payload.connection_string is not None:
        base_cfg = dict(connector.config or {})
        if payload.config:
            base_cfg.update(payload.config)
        resolved_cfg, resolved_secret = _resolve_config_and_secret(
            base_cfg, payload.secret, payload.connection_string
        )
        impl = PostgresConnector()
        validated_cfg = impl.validate_config(resolved_cfg).model_dump()
        connector.config = validated_cfg
        if resolved_secret:
            ciphertext, nonce, key_id, fingerprint = encrypt_secret(
                db=db,
                tenant_id=tenant_id,
                connector_id=connector.id,
                purpose="db_password",
                plaintext=resolved_secret,
            )
            connector.secret_ciphertext = ciphertext
            connector.secret_nonce = nonce
            connector.key_id = key_id
            connector.secret_fingerprint = fingerprint
    elif payload.secret:
        ciphertext, nonce, key_id, fingerprint = encrypt_secret(
            db=db,
            tenant_id=tenant_id,
            connector_id=connector.id,
            purpose="db_password",
            plaintext=payload.secret,
        )
        connector.secret_ciphertext = ciphertext
        connector.secret_nonce = nonce
        connector.key_id = key_id
        connector.secret_fingerprint = fingerprint

    audit = ConnectorAudit(
        tenant_id=tenant_id,
        connector_id=connector.id,
        event="connector_updated",
        actor_user_id=user_id,
        details={"name": connector.name, "enabled": connector.enabled},
    )
    db.add(audit)
    db.commit()
    db.refresh(connector)
    return ConnectorResponse.from_orm_model(connector)


@router.delete("/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connector(
    connector_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Delete a connector."""
    tenant_id = require_tenant(auth)
    user_id = auth.user.id if auth.user else None
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    audit = ConnectorAudit(
        tenant_id=tenant_id,
        connector_id=connector_id,
        event="connector_deleted",
        actor_user_id=user_id,
        details={"name": connector.name},
    )
    db.add(audit)
    db.delete(connector)
    db.commit()
    return None


@router.post("/{connector_id}/test", response_model=ConnectionTestResult)
def test_existing_connector(
    connector_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Test reachability and privilege compliance for an existing saved connector."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    from vault.keys import decrypt_secret
    password = decrypt_secret(
        db=db,
        tenant_id=tenant_id,
        connector_id=connector.id,
        purpose="db_password",
        ciphertext=bytes(connector.secret_ciphertext),
        nonce=bytes(connector.secret_nonce),
    )

    from connectors.registry import get_connector_impl
    impl = get_connector_impl(connector.type)
    return impl.test_connection(connector.config, {"password": password})


@router.post("/test-config", response_model=ConnectionTestResult)
@router.post("/test", response_model=ConnectionTestResult)
def test_ephemeral_config(
    payload: ConnectorTestRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
):
    """Test reachability, privileges, and discover tables before saving a connector."""
    impl = PostgresConnector()
    try:
        resolved_cfg, resolved_secret = _resolve_config_and_secret(
            payload.config, payload.secret, payload.connection_string
        )
    except Exception as e:
        return ConnectionTestResult(
            success=False,
            message=_safe_config_error(e),
            refusal_reason="INVALID_CONNECTION_STRING",
        )
    return impl.test_connection(resolved_cfg, {"password": resolved_secret})


@router.post("/{connector_id}/discover", response_model=CatalogDiscoveryResult)
def discover_catalog(
    connector_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Discover tables, columns, and exclusions for a saved connector."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    from vault.keys import decrypt_secret
    password = decrypt_secret(
        db=db,
        tenant_id=tenant_id,
        connector_id=connector.id,
        purpose="db_password",
        ciphertext=bytes(connector.secret_ciphertext),
        nonce=bytes(connector.secret_nonce),
    )

    from connectors.registry import get_connector_impl
    impl = get_connector_impl(connector.type)
    return impl.discover(connector.config, {"password": password})


@router.post("/{connector_id}/sync")
def trigger_manual_sync(
    connector_id: int,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Trigger a manual sync run protected by advisory lock."""
    tenant_id = require_tenant(auth)
    user_id = auth.user.id if auth.user else None
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    result = trigger_sync(
        db=db,
        tenant_id=tenant_id,
        connector_id=connector.id,
        actor_user_id=user_id,
    )
    return result


@router.get("/{connector_id}/runs")
def list_sync_runs(
    connector_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """List recent synchronization runs for a connector."""
    tenant_id = require_tenant(auth)
    set_tenant_context(db, tenant_id)
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    runs = db.query(SyncRun).filter(
        SyncRun.connector_id == connector_id,
        SyncRun.tenant_id == tenant_id,
    ).order_by(SyncRun.started_at.desc()).limit(20).all()

    return [
        {
            "id": r.id,
            "status": r.status,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "stats": r.stats,
            "error": r.error,
        }
        for r in runs
    ]
