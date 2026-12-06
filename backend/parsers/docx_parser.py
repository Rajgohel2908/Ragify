"""
parsers/docx_parser.py — Extracts text from a .docx file using python-docx.
Returns a dict with paragraph count and full text.
"""

from docx import Document


def parse_docx(filepath: str) -> dict:
    """
    Read every paragraph in the DOCX and join them with newlines.
    Returns:
        {
            "paragraph_count": int,
            "full_text": str
        }
    """
    doc = Document(filepath)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

    tables_md = []
    for tbl in doc.tables:
        rows_txt = []
        for r_idx, row in enumerate(tbl.rows):
            cells = [c.text.strip().replace("\n", " ").replace("|", "\\|") for c in row.cells]
            rows_txt.append("| " + " | ".join(cells) + " |")
            if r_idx == 0:
                rows_txt.append("| " + " | ".join("---" for _ in cells) + " |")
        if rows_txt:
            tables_md.append("\n".join(rows_txt))

    parts = list(paragraphs)
    if tables_md:
        parts.extend(tables_md)

    return {
        "paragraph_count": len(paragraphs),
        "table_count": len(tables_md),
        "full_text": "\n\n".join(parts) if tables_md else "\n".join(paragraphs),
    }
