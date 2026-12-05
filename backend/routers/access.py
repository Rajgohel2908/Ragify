"""
backend/routers/access.py — Console Access Management and "Simulate As" Debug API.
Stages C, D, and E of Ragify Connections.
"""
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, set_tenant_context, SemanticTable, SemanticColumn, Metric
from auth.dependencies import AuthContext, get_current_auth, require_role
from access.scope import Scope, ScopeType
from semantic.catalog import (
    list_semantic_tables,
    register_semantic_table,
    register_metric,
)
from semantic.executor import SemanticExecutor

router = APIRouter(prefix="/console/access", tags=["access"])


class UpdateTableAccessRequest(BaseModel):
    access_class: str = Field(..., description="'public' | 'user_scoped' | 'private'")
    owner_key_column: Optional[str] = Field(None, description="Required if user_scoped")
    description: Optional[str] = None


class MetricCreateRequest(BaseModel):
    name: str
    formula: str
    table_id: Optional[int] = None
    access_class: str = "private"
    filters: Optional[Dict[str, Any]] = None
    description: Optional[str] = None


class SimulateQueryRequest(BaseModel):
    question: str
    simulate_type: str = Field("anonymous", description="'anonymous' | 'user' | 'staff'")
    user_sub: Optional[str] = Field(None, description="End-user sub / ID (required for user simulation)")
    table_name: Optional[str] = None
    metric_name: Optional[str] = None


@router.get("/tables")
def get_tables(
    auth: AuthContext = Depends(require_role(["owner", "admin", "member", "viewer"])),
    db: Session = Depends(get_db),
):
    """List all semantic tables, their columns, and their access classes."""
    set_tenant_context(db, auth.tenant.id)
    return list_semantic_tables(db, auth.tenant.id)


@router.put("/tables/{table_id}")
def update_table_access(
    table_id: int,
    req: UpdateTableAccessRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Configure access class and owner key column for a table."""
    set_tenant_context(db, auth.tenant.id)
    if req.access_class not in ("public", "user_scoped", "private"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid access_class '{req.access_class}'. Must be 'public', 'user_scoped', or 'private'."
        )
    if req.access_class == "user_scoped" and not req.owner_key_column:
        raise HTTPException(
            status_code=400,
            detail="owner_key_column is required when access_class is 'user_scoped'."
        )

    table = db.query(SemanticTable).filter(
        SemanticTable.id == table_id,
        SemanticTable.tenant_id == auth.tenant.id,
    ).first()
    if not table:
        raise HTTPException(status_code=404, detail="Semantic table not found")

    table.access_class = req.access_class
    table.owner_key_column = req.owner_key_column
    if req.description is not None:
        table.description = req.description

    db.commit()
    db.refresh(table)
    return {
        "status": "updated",
        "id": table.id,
        "table_name": table.table_name,
        "access_class": table.access_class,
        "owner_key_column": table.owner_key_column,
    }


@router.get("/metrics")
def get_metrics(
    auth: AuthContext = Depends(require_role(["owner", "admin", "member", "viewer"])),
    db: Session = Depends(get_db),
):
    """List all calculated metrics for this tenant."""
    set_tenant_context(db, auth.tenant.id)
    metrics = db.query(Metric).filter(Metric.tenant_id == auth.tenant.id).order_by(Metric.id.asc()).all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "formula": m.formula,
            "table_id": m.table_id,
            "access_class": m.access_class,
            "filters": m.filters,
            "description": m.description,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in metrics
    ]


@router.post("/metrics")
def create_metric(
    req: MetricCreateRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Create a new metric."""
    set_tenant_context(db, auth.tenant.id)
    metric = register_metric(
        db=db,
        tenant_id=auth.tenant.id,
        name=req.name,
        formula=req.formula,
        table_id=req.table_id,
        access_class=req.access_class,
        filters=req.filters,
        description=req.description,
    )
    return {"status": "created", "id": metric.id, "name": metric.name}


@router.post("/simulate")
def simulate_query(
    req: SimulateQueryRequest,
    auth: AuthContext = Depends(require_role(["owner", "admin", "member"])),
    db: Session = Depends(get_db),
):
    """
    Simulate As Verification Tool:
    Allows staff to test queries as Anonymous, End-User (specific sub), or Staff.
    Inspects reachable tables, injected filters, and return results.
    """
    set_tenant_context(db, auth.tenant.id)

    # 1. Build simulated scope
    sim_type = req.simulate_type.lower().strip()
    if sim_type == "anonymous":
        scope = Scope.staff(user_id=str(auth.user.id), role=auth.role, simulate_as={"type": "anonymous"})
    elif sim_type == "user":
        if not req.user_sub:
            raise HTTPException(status_code=400, detail="user_sub is required when simulate_type is 'user'")
        scope = Scope.staff(user_id=str(auth.user.id), role=auth.role, simulate_as={"type": "user", "sub": req.user_sub})
    elif sim_type == "staff":
        scope = Scope.staff(user_id=str(auth.user.id), role=auth.role)
    else:
        raise HTTPException(status_code=400, detail="simulate_type must be 'anonymous', 'user', or 'staff'")

    allowed_classes = scope.allowed_access_classes()

    # 2. Inspect reachable vs blocked tables
    all_tables = db.query(SemanticTable).filter(SemanticTable.tenant_id == auth.tenant.id).all()
    reachable_tables = [t.table_name for t in all_tables if t.access_class in allowed_classes]
    blocked_tables = [t.table_name for t in all_tables if t.access_class not in allowed_classes]

    # 3. Execute query
    result = SemanticExecutor.execute(
        db=db,
        tenant_id=auth.tenant.id,
        scope=scope,
        question=req.question,
        table_name=req.table_name,
        metric_name=req.metric_name,
    )

    return {
        "resolved_scope": {
            "scope_type": scope.scope_type.value,
            "effective_type": sim_type,
            "effective_sub": scope.effective_user_sub(),
            "allowed_classes": allowed_classes,
        },
        "reachable_tables": reachable_tables,
        "blocked_tables": blocked_tables,
        "injected_filter": result.injected_filter,
        "result": {
            "status": result.status,
            "answer": result.answer,
            "value": result.value,
            "evidence_count": result.evidence_count,
            "table_name": result.table_name,
            "metric_name": result.metric_name,
            "details": result.details,
        }
    }
