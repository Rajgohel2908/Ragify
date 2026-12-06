"""
backend/semantic/executor.py — Deterministic Scoped Semantic Executor.
Stage D of Ragify Connections.

Executes semantic queries and metrics with strict data access enforcement:
- Public: accessible by anyone.
- User-scoped: strictly filtered by owner_key = :sub for users; inaccessible to anonymous visitors.
- Private: accessible ONLY by staff. Fails closed without leaking schema or existence to non-staff.
- NO arbitrary LLM SQL generation. Parameter-bound queries only.
"""
import re
import logging
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field
from sqlalchemy.orm import Session
from sqlalchemy import text

from db import Record, SemanticTable, SemanticColumn, Metric
from access.scope import Scope

logger = logging.getLogger(__name__)

NUMERIC_REGEX = re.compile(r"^\s*-?[0-9][0-9,]*(\.[0-9]+)?\s*$")


@dataclass
class SemanticQueryResult:
    status: str                         # "success" | "empty" | "unauthorized"
    answer: str
    table_name: Optional[str] = None
    metric_name: Optional[str] = None
    value: Optional[Any] = None
    evidence_count: int = 0
    injected_filter: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)


def _clean_numeric(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if NUMERIC_REGEX.match(s):
        try:
            return float(s.replace(",", ""))
        except ValueError:
            return None
    return None


class SemanticExecutor:
    """
    Deterministic executor for metrics and tabular aggregations with row-level ownership.
    """

    @staticmethod
    def execute(
        db: Session,
        tenant_id: int,
        scope: Scope,
        question: str,
        table_name: Optional[str] = None,
        metric_name: Optional[str] = None,
    ) -> SemanticQueryResult:
        """
        Execute a question or metric against the semantic layer under the caller's scope.
        """
        q_lower = question.lower().strip()

        # 1. Resolve target metric first if metric_name provided so table ownership is exact
        target_metric: Optional[Metric] = None
        if metric_name:
            target_metric = db.query(Metric).filter(
                Metric.tenant_id == tenant_id,
                Metric.name == metric_name,
            ).first()

        # Resolve target table
        target_table: Optional[SemanticTable] = None
        if table_name:
            target_table = db.query(SemanticTable).filter(
                SemanticTable.tenant_id == tenant_id,
                SemanticTable.table_name == table_name
            ).first()
        elif target_metric and target_metric.table_id:
            target_table = db.query(SemanticTable).filter(
                SemanticTable.tenant_id == tenant_id,
                SemanticTable.id == target_metric.table_id,
            ).first()
        else:
            # Match table name or synonyms from question
            tables = db.query(SemanticTable).filter(SemanticTable.tenant_id == tenant_id).all()
            for t in tables:
                t_words = t.table_name.lower().replace("_", " ").split()
                if any(w in q_lower for w in t_words) or t.table_name.lower() in q_lower:
                    target_table = t
                    break
            # If still not found, check columns synonyms
            if not target_table:
                cols = db.query(SemanticColumn).filter(SemanticColumn.tenant_id == tenant_id).all()
                for c in cols:
                    syns = c.synonyms or [c.column_name]
                    if any(syn.lower() in q_lower for syn in syns):
                        target_table = db.query(SemanticTable).filter(
                            SemanticTable.id == c.table_id
                        ).first()
                        if target_table:
                            break

        if not target_table:
            return SemanticQueryResult(
                status="empty",
                answer="No relevant structured data found.",
                evidence_count=0
            )

        # 2. Scope access enforcement on the table
        allowed_classes = scope.allowed_access_classes()
        if target_table.access_class not in allowed_classes:
            # Fail closed: generic empty response. Do NOT leak that the table exists or is private.
            logger.info(
                f"[ACCESS_CONTROL] Blocked query on table '{target_table.table_name}' "
                f"(access_class='{target_table.access_class}') for scope_type='{scope.scope_type}'"
            )
            return SemanticQueryResult(
                status="empty",
                answer="No relevant structured data found.",
                evidence_count=0
            )

        # 3. Determine row-level ownership filter for user_scoped tables
        injected_filter_str: Optional[str] = None
        user_sub: Optional[str] = None

        if target_table.access_class == "user_scoped":
            owner_col = target_table.owner_key_column
            if not owner_col:
                logger.error(f"Misconfigured user_scoped table '{target_table.table_name}': missing owner_key_column")
                return SemanticQueryResult(status="empty", answer="No data available.", evidence_count=0)

            # Check if caller has user identity
            user_sub = scope.effective_user_sub()
            if not user_sub:
                # Anonymous visitors cannot see user_scoped data
                return SemanticQueryResult(
                    status="empty",
                    answer="No relevant records found.",
                    evidence_count=0
                )
            injected_filter_str = f"{owner_col} = '{user_sub}'"

        # 4. Resolve operation and target column / metric
        if target_metric is None and metric_name:
            target_metric = db.query(Metric).filter(
                Metric.tenant_id == tenant_id,
                Metric.name == metric_name
            ).first()

        # Check metric access if metric found
        if target_metric and target_metric.access_class not in allowed_classes:
            return SemanticQueryResult(status="empty", answer="No data available.", evidence_count=0)

        # Infer operation (COUNT, SUM, AVG, MIN, MAX)
        op = "count"
        target_col_name: Optional[str] = None

        if target_metric:
            # Parse formula: e.g. SUM(amount) or COUNT(id)
            m_formula = target_metric.formula.strip()
            match = re.match(r"(?i)^(COUNT|SUM|AVG|MIN|MAX)\((.*?)\)$", m_formula)
            if match:
                op = match.group(1).lower()
                target_col_name = match.group(2).strip()
        else:
            # Hinglish and English intent detection
            if any(w in q_lower for w in ("kharcha", "spend", "sum", "total", "kul", "amount", "revenue", "bill")):
                op = "sum"
            elif any(w in q_lower for w in ("average", "avg", "madhya", "ausat")):
                op = "avg"
            elif any(w in q_lower for w in ("max", "highest", "maximum", "sabse jyada", "bada")):
                op = "max"
            elif any(w in q_lower for w in ("min", "lowest", "minimum", "sabse kam", "chhota")):
                op = "min"
            elif any(w in q_lower for w in ("count", "kitne", "how many", "number of", "sankhya", "ginti")):
                op = "count"

            # Match column for numeric ops
            table_cols = db.query(SemanticColumn).filter(
                SemanticColumn.tenant_id == tenant_id,
                SemanticColumn.table_id == target_table.id
            ).all()

            for c in table_cols:
                syns = c.synonyms or [c.column_name]
                if any(syn.lower() in q_lower for syn in syns):
                    target_col_name = c.column_name
                    break

            if not target_col_name and op in ("sum", "avg", "min", "max"):
                # Default to first measure column
                measure_col = next((c for c in table_cols if c.is_measure), None)
                if measure_col:
                    target_col_name = measure_col.column_name
                else:
                    op = "count"

        # 5. Execute Scoped Query over Records (latest active version only, fail closed if no source_id)
        if target_table.source_id is None:
            return SemanticQueryResult(
                status="empty",
                answer="No linked source found for this table.",
                evidence_count=0,
            )

        from db import SourceVersion
        from sqlalchemy import func as _sql_func
        latest_ver = (
            db.query(_sql_func.max(SourceVersion.version_no))
            .filter(SourceVersion.source_id == target_table.source_id)
            .scalar()
        )
        if latest_ver is None:
            latest_ver = (
                db.query(_sql_func.max(Record.version_no))
                .filter(Record.source_id == target_table.source_id)
                .scalar()
            ) or 1

        # Base filter: source_id, latest version_no, status='active'
        records_query = db.query(Record).filter(
            Record.tenant_id == tenant_id,
            Record.source_id == target_table.source_id,
            Record.version_no == latest_ver,
            Record.status == "active",
        )

        all_records = records_query.all()

        # Apply row-level scoping and any metric filters in memory / safely
        matching_rows = []
        for r in all_records:
            d = r.data or {}
            # Check owner filter
            if injected_filter_str and user_sub is not None:
                row_owner = str(d.get(target_table.owner_key_column, "")).strip()
                if row_owner != str(user_sub).strip():
                    continue

            # Check metric filters if any
            if target_metric and target_metric.filters:
                skip = False
                for fk, fv in target_metric.filters.items():
                    if str(d.get(fk, "")).strip().lower() != str(fv).strip().lower():
                        skip = True
                        break
                if skip:
                    continue

            matching_rows.append(d)

        count_matched = len(matching_rows)
        if count_matched == 0:
            return SemanticQueryResult(
                status="success",
                table_name=target_table.table_name,
                metric_name=target_metric.name if target_metric else f"{op}_{target_col_name or 'rows'}",
                value=0 if op in ("count", "sum") else None,
                evidence_count=0,
                injected_filter=injected_filter_str,
                answer=f"Found 0 records in {target_table.table_name} matching your criteria."
            )

        # Compute result value
        if op == "count":
            result_val = count_matched
            ans = f"Total count of records in {target_table.table_name} is {result_val}."
            if injected_filter_str:
                ans = f"You have {result_val} {target_table.table_name} records."
        else:
            # Numeric calculations
            num_vals = []
            for d in matching_rows:
                raw_v = d.get(target_col_name)
                c_num = _clean_numeric(raw_v)
                if c_num is not None:
                    num_vals.append(c_num)

            if not num_vals:
                return SemanticQueryResult(
                    status="success",
                    table_name=target_table.table_name,
                    value=None,
                    evidence_count=count_matched,
                    injected_filter=injected_filter_str,
                    answer=f"No numeric values found in column '{target_col_name}' across {count_matched} records."
                )

            if op == "sum":
                result_val = round(sum(num_vals), 2)
                ans = f"The total {target_col_name} is {result_val:,.2f} across {len(num_vals)} records."
            elif op == "avg":
                result_val = round(sum(num_vals) / len(num_vals), 2)
                ans = f"The average {target_col_name} is {result_val:,.2f}."
            elif op == "max":
                result_val = max(num_vals)
                ans = f"The maximum {target_col_name} is {result_val}."
            elif op == "min":
                result_val = min(num_vals)
                ans = f"The minimum {target_col_name} is {result_val}."
            else:
                result_val = len(num_vals)
                ans = f"Count: {result_val}"

        return SemanticQueryResult(
            status="success",
            table_name=target_table.table_name,
            metric_name=target_metric.name if target_metric else f"{op}_{target_col_name or 'rows'}",
            value=result_val,
            evidence_count=count_matched,
            injected_filter=injected_filter_str,
            answer=ans,
            details={
                "operation": op,
                "target_column": target_col_name,
                "access_class": target_table.access_class,
            }
        )
