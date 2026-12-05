"""
backend/semantic/catalog.py — Semantic Layer Catalog.
Stage D of Ragify Connections.

Manages semantic_tables, semantic_columns, metrics, synonyms (including Hinglish/alternate spellings),
and default private import behaviors.
"""
import re
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import text

from db import SemanticTable, SemanticColumn, Metric, Source, Record
from access.scope import Scope

# Common business, e-commerce & financial synonyms (English + Hinglish/Vernacular)
COMMON_SYNONYMS: Dict[str, List[str]] = {
    "price": ["price", "cost", "bhav", "daam", "keemat", "mrp", "rate", "shulk"],
    "cost": ["cost", "price", "bhav", "daam", "keemat", "mrp", "rate", "shulk"],
    "amount": ["amount", "spend", "kharcha", "total", "kul", "bill", "value", "sum", "rakam"],
    "spend": ["spend", "amount", "kharcha", "total", "expenditure", "vyay"],
    "total_spend": ["total spend", "kul kharcha", "total expenditure", "total amount", "kul rakam"],
    "balance": ["balance", "khata", "hisab", "due", "remaining", "outstanding", "baaki", "shesh"],
    "quantity": ["quantity", "qty", "nag", "count", "ginti", "sankhya", "units", "matra"],
    "count": ["count", "ginti", "sankhya", "number", "kul sankhya"],
    "customer_id": ["customer_id", "user_id", "client_id", "grahak", "customer", "buyer_id", "sub"],
    "customer": ["customer", "grahak", "client", "buyer", "user", "upbhokta"],
    "order": ["order", "booking", "sauda", "kharidari", "transaction", "aadesh"],
    "order_id": ["order_id", "booking_id", "sauda_no", "order_no", "bill_no"],
    "status": ["status", "sthiti", "halat", "stage", "avastha"],
    "date": ["date", "tarikh", "samay", "time", "created_at", "dinank"],
    "notes": ["notes", "tippani", "remarks", "comments", "internal_notes", "khas_baat"],
    "description": ["description", "vivaran", "details", "jankari"],
    "name": ["name", "naam", "title", "shirshak"],
}


def get_default_synonyms_for_column(col_name: str) -> List[str]:
    """Return appropriate English and Hinglish synonyms for a given column name."""
    col_clean = col_name.strip().lower()
    for root_key, syn_list in COMMON_SYNONYMS.items():
        if col_clean == root_key or col_clean.startswith(f"{root_key}_") or col_clean.endswith(f"_{root_key}"):
            return list(syn_list)
    return [col_clean]


def list_semantic_tables(db: Session, tenant_id: int) -> List[Dict[str, Any]]:
    """List all semantic tables for the tenant with column summaries."""
    tables = db.query(SemanticTable).filter(SemanticTable.tenant_id == tenant_id).order_by(SemanticTable.id.asc()).all()
    results = []
    for t in tables:
        cols = db.query(SemanticColumn).filter(
            SemanticColumn.tenant_id == tenant_id,
            SemanticColumn.table_id == t.id
        ).all()
        results.append({
            "id": t.id,
            "source_id": t.source_id,
            "table_name": t.table_name,
            "access_class": t.access_class,
            "owner_key_column": t.owner_key_column,
            "description": t.description,
            "columns": [
                {
                    "id": c.id,
                    "column_name": c.column_name,
                    "data_type": c.data_type,
                    "synonyms": c.synonyms or [],
                    "is_dimension": c.is_dimension,
                    "is_measure": c.is_measure,
                    "description": c.description,
                }
                for c in cols
            ]
        })
    return results


def get_semantic_table(db: Session, tenant_id: int, table_name: str) -> Optional[SemanticTable]:
    """Retrieve a semantic table by name within tenant."""
    return db.query(SemanticTable).filter(
        SemanticTable.tenant_id == tenant_id,
        SemanticTable.table_name == table_name
    ).first()


def register_semantic_table(
    db: Session,
    tenant_id: int,
    table_name: str,
    source_id: Optional[int] = None,
    access_class: str = "private",
    owner_key_column: Optional[str] = None,
    description: Optional[str] = None,
) -> SemanticTable:
    """
    Register or update a semantic table. Defaults to access_class='private'.
    """
    if access_class not in ("public", "user_scoped", "private"):
        raise ValueError(f"Invalid access_class '{access_class}'")
    if access_class == "user_scoped" and not owner_key_column:
        raise ValueError("owner_key_column is required when access_class is 'user_scoped'")

    table = get_semantic_table(db, tenant_id, table_name)
    if table:
        table.access_class = access_class
        table.owner_key_column = owner_key_column
        if source_id is not None:
            table.source_id = source_id
        if description is not None:
            table.description = description
    else:
        table = SemanticTable(
            tenant_id=tenant_id,
            source_id=source_id,
            table_name=table_name,
            access_class=access_class,
            owner_key_column=owner_key_column,
            description=description,
        )
        db.add(table)
    db.commit()
    db.refresh(table)
    return table


def register_semantic_column(
    db: Session,
    tenant_id: int,
    table_id: int,
    column_name: str,
    data_type: str = "text",
    synonyms: Optional[List[str]] = None,
    is_dimension: bool = False,
    is_measure: bool = False,
    description: Optional[str] = None,
) -> SemanticColumn:
    """Register or update a semantic column on a table."""
    col = db.query(SemanticColumn).filter(
        SemanticColumn.tenant_id == tenant_id,
        SemanticColumn.table_id == table_id,
        SemanticColumn.column_name == column_name,
    ).first()

    syn_list = synonyms if synonyms is not None else get_default_synonyms_for_column(column_name)

    if col:
        col.data_type = data_type
        col.synonyms = syn_list
        col.is_dimension = is_dimension
        col.is_measure = is_measure
        if description is not None:
            col.description = description
    else:
        col = SemanticColumn(
            tenant_id=tenant_id,
            table_id=table_id,
            column_name=column_name,
            data_type=data_type,
            synonyms=syn_list,
            is_dimension=is_dimension,
            is_measure=is_measure,
            description=description,
        )
        db.add(col)
    db.commit()
    db.refresh(col)
    return col


def register_metric(
    db: Session,
    tenant_id: int,
    name: str,
    formula: str,
    table_id: Optional[int] = None,
    access_class: str = "private",
    filters: Optional[Dict[str, Any]] = None,
    description: Optional[str] = None,
) -> Metric:
    """Register or update a calculated metric."""
    if access_class not in ("public", "user_scoped", "private"):
        raise ValueError(f"Invalid access_class '{access_class}'")

    metric = db.query(Metric).filter(
        Metric.tenant_id == tenant_id,
        Metric.name == name
    ).first()

    if metric:
        metric.formula = formula
        metric.table_id = table_id
        metric.access_class = access_class
        metric.filters = filters or {}
        if description is not None:
            metric.description = description
    else:
        metric = Metric(
            tenant_id=tenant_id,
            name=name,
            formula=formula,
            table_id=table_id,
            access_class=access_class,
            filters=filters or {},
            description=description,
        )
        db.add(metric)
    db.commit()
    db.refresh(metric)
    return metric


def auto_register_source_table(
    db: Session,
    tenant_id: int,
    source_id: int,
    table_name: str,
    columns: Optional[List[Dict[str, Any]]] = None,
) -> SemanticTable:
    """
    Auto-register a table imported from a connector or file source into the semantic catalog.
    Defaults access_class='private' to fail closed until staff configures it.
    """
    table = register_semantic_table(
        db=db,
        tenant_id=tenant_id,
        table_name=table_name,
        source_id=source_id,
        access_class="private",  # Safe by default
        description=f"Auto-imported table {table_name}",
    )

    if columns:
        for c in columns:
            c_name = c.get("name") or c.get("column_name")
            if not c_name:
                continue
            c_type = c.get("data_type") or c.get("type") or "text"
            is_num = any(t in c_type.lower() for t in ("int", "float", "numeric", "decimal", "double"))
            is_measure = is_num and c_name.lower() not in ("id", "tenant_id", "source_id", "row_index")
            is_dimension = not is_measure

            register_semantic_column(
                db=db,
                tenant_id=tenant_id,
                table_id=table.id,
                column_name=c_name,
                data_type=c_type,
                synonyms=get_default_synonyms_for_column(c_name),
                is_dimension=is_dimension,
                is_measure=is_measure,
            )

    return table
