"""
structured/render.py — Pure deterministic text renderer for structured query results.

Produces clean, human-readable answers in English with full lineage metadata,
row counts, non-numeric exclusion notes, and data quality warnings.
Zero LLM calls.
"""

from typing import Dict, Any


def render_answer(result: Dict[str, Any]) -> str:
    """
    Renders structured query result into a clean, deterministic English answer string.
    Example:
    "Average Salary where City = Mumbai: 54,200.50 (computed from 37 active rows of employees_messy.csv v2; 3 rows had non-numeric values and were excluded)"
    """
    template = result.get("template", "")
    if template == "overview":
        ov_sources = result.get("overview_sources") or []
        tbls = [s for s in ov_sources if s.get("kind") == "table"]
        docs = [s for s in ov_sources if s.get("kind") != "table"]
        ov_lines = [
            f"Workspace overview ({len(ov_sources)} active source(s): {len(tbls)} structured table(s), {len(docs)} document source(s)):"
        ]
        if tbls:
            ov_lines.append("")
            ov_lines.append("Structured tables (entity records & schema):")
            for s in tbls:
                cols = s.get("columns") or []
                col_preview = ", ".join(cols[:10]) + (f", ... (+{len(cols) - 10} more)" if len(cols) > 10 else "")
                ov_lines.append(
                    f"- {s['source_name']} (v{s.get('version', 1)}): {s.get('rows_used', 0):,} active rows | columns: {col_preview or 'none'}"
                )
        if docs:
            ov_lines.append("")
            ov_lines.append("Documents:")
            for s in docs:
                snip = f" — \"{s['snippet']}\"" if s.get("snippet") else ""
                ov_lines.append(
                    f"- {s['source_name']}: {s.get('document_count', 0)} document(s), {s.get('chunk_count', 0)} chunk(s){snip}"
                )
        return "\n".join(ov_lines)

    if template == "list":
        list_rows = result.get("list_rows") or []
        where_str_list = ""
        if result.get("filters"):
            fparts = [f"{f.get('column', '')} = {f.get('value', '')}" for f in result["filters"]]
            where_str_list = f" where {' and '.join(fparts)}"
        src_n = result.get("source_name", "dataset")
        ver_n = result.get("version", 1)
        tot_n = result.get("rows_considered", len(list_rows))
        out_lines = [f"Records from {src_n} v{ver_n}{where_str_list} ({tot_n:,} active row(s)):"]
        for r in list_rows:
            id_v = r.get("identifier_value", "")
            flds = r.get("fields") or {}
            fld_str = ", ".join(f"{k}: {v}" for k, v in flds.items())
            if fld_str:
                out_lines.append(f"- {id_v} ({fld_str})")
            else:
                out_lines.append(f"- {id_v}")
        if result.get("list_truncated"):
            out_lines.append(f"(Showing first {len(list_rows)} of {tot_n:,} matching active rows)")
        return "\n".join(out_lines)

    op = result.get("op", "count").lower()
    op_labels = {
        "count": "Count",
        "sum": "Total",
        "avg": "Average",
        "min": "Minimum",
        "max": "Maximum",
    }
    op_label = op_labels.get(op, op.capitalize())

    col = result.get("column")
    col_str = f" {col}" if col else (" of records" if op == "count" and not result.get("group_by") else "")

    # Filters rendering with canonical spelling and spelling variants
    filters = result.get("filters", [])
    filter_parts = []
    for f in filters:
        col_name = f.get("column", "")
        val_name = f.get("value", "")
        variants = f.get("variants", [])
        if len(variants) > 1:
            var_str = ", ".join(variants)
            filter_parts.append(f"{col_name} = {val_name} (matched {len(variants)} spelling variants: {var_str})")
        else:
            filter_parts.append(f"{col_name} = {val_name}")

    where_str = f" where {' and '.join(filter_parts)}" if filter_parts else ""

    # Lineage and accounting notes
    rows_used = result.get("rows_used", 0)
    source_name = result.get("source_name", "dataset")
    version = result.get("version", 1)
    meta_parts = [f"computed from {rows_used} active rows of {source_name} v{version}"]

    excl = result.get("rows_excluded_non_numeric", 0)
    if excl > 0:
        meta_parts.append(f"{excl} rows had non-numeric values and were excluded")

    # Bug 3(a): Never print "N rows were null" for count templates without a column;
    # print null counts only for column templates and only when > 0.
    nulls = result.get("rows_null", 0)
    if col and nulls > 0:
        meta_parts.append(f"{nulls} rows were null")

    meta_str = "; ".join(meta_parts)

    group_by = result.get("group_by")
    lines = []

    if result.get("is_multi_source") and result.get("per_source"):
        val = result.get("result_value")
        if val is None:
            val_str = "None"
        elif isinstance(val, float):
            val_str = f"{int(val):,}" if val.is_integer() else f"{val:,.2f}"
        elif isinstance(val, int):
            val_str = f"{val:,}"
        else:
            val_str = str(val)

        lines.append(f"Combined {op_label}{col_str}{where_str}: {val_str} (computed across {len(result['per_source'])} sources, {rows_used} total active rows)")
        lines.append("Per-source breakdown:")
        for sub in result["per_source"]:
            sv = sub.get("result_value")
            if sv is None:
                sv_str = "None"
            elif isinstance(sv, float):
                sv_str = f"{int(sv):,}" if sv.is_integer() else f"{sv:,.2f}"
            elif isinstance(sv, int):
                sv_str = f"{sv:,}"
            else:
                sv_str = str(sv)
            lines.append(f"- {sub['source_name']} v{sub['version']}: {sv_str} ({sub.get('rows_used', 0)} active rows)")

    elif template == "top_n":
        top_rows = result.get("top_rows", [])
        top_n = result.get("top_n", 1)
        col_display = col or "value"
        if op == "max":
            title = f"Top {top_n} Highest {col_display}" if top_n > 1 else f"Highest {col_display}"
        else:
            title = f"Top {top_n} Lowest {col_display}" if top_n > 1 else f"Lowest {col_display}"

        lines.append(f"{title}{where_str}:")
        for r in top_rows:
            id_val = r.get("identifier_value", "")
            t_val = r.get("target_value")
            if isinstance(t_val, float):
                t_val_str = f"{int(t_val):,}" if t_val.is_integer() else f"{t_val:,.2f}"
            elif isinstance(t_val, int):
                t_val_str = f"{t_val:,}"
            else:
                t_val_str = str(t_val)

            disp_dict = r.get("display_columns", {})
            disp_parts = [f"{k}: {v}" for k, v in disp_dict.items() if v is not None and str(v).strip()]
            disp_str = f" ({', '.join(disp_parts)})" if disp_parts else ""
            outlier_str = ""
            if r.get("is_outlier") or r.get("outlier_annotation") == "Phase 3 outlier flag":
                outlier_str = " [Phase 3 outlier flag]"
            elif r.get("is_iqr_outlier") or r.get("outlier_annotation") == "potential outlier (IQR rule)":
                outlier_str = " [potential outlier (IQR rule)]"
            lines.append(f"- {id_val}: {col_display} {t_val_str}{disp_str}{outlier_str}")

        lines.append(f"({meta_str})")

    elif group_by:
        header = f"{op_label}{col_str} by {group_by}{where_str}:"
        lines.append(header)
        for g in result.get("groups", []):
            val = g.get("value")
            if val is None:
                val_str = "None"
            elif isinstance(val, float):
                val_str = f"{val:,.2f}"
            elif isinstance(val, int):
                val_str = f"{val:,}"
            else:
                val_str = str(val)

            g_used = g.get("rows_used", 0)
            lines.append(f"- {g['group']}: {val_str} ({g_used} active rows)")

        groups_cut = result.get("groups_cut", 0)
        if groups_cut > 0:
            lines.append(f"- ... ({groups_cut} additional groups cut)")

        lines.append(f"({meta_str})")

    else:
        val = result.get("result_value")
        if val is None:
            val_str = "None"
        elif isinstance(val, float):
            val_str = f"{val:,.2f}"
        elif isinstance(val, int):
            val_str = f"{val:,}"
        else:
            val_str = str(val)

        main_text = f"{op_label}{col_str}{where_str}: {val_str} ({meta_str})"
        lines.append(main_text)

        if op in ("avg", "sum") and result.get("excluding_outliers_value") is not None:
            ex_count = result.get("outliers_count", 0)
            ex_val = result["excluding_outliers_value"]
            if isinstance(ex_val, float):
                ex_val_str = f"{int(ex_val):,}" if ex_val.is_integer() else f"{ex_val:,.2f}"
            elif isinstance(ex_val, int):
                ex_val_str = f"{ex_val:,}"
            else:
                ex_val_str = str(ex_val)
            prefix = "Average" if op == "avg" else "Total"
            lines.append(f"{prefix} without {ex_count} potential outlier(s): {ex_val_str}")

    # Append quality notes if present
    notes = result.get("data_quality_notes", [])
    if notes:
        lines.append("\nData Quality Notes:")
        for note in notes:
            lines.append(f"- {note}")

    return "\n".join(lines)
