"""
indexing/chunker.py — Pure chunking functions for Phase 4 baseline RAG.

Splits active documents and serializes active structured records into clean chunks
ready for embedding. Enforces status='active', duplicate skipping, and metadata tracking.
"""

import re
from typing import List, Dict, Any, Optional
import pandas as pd
from langchain_text_splitters import RecursiveCharacterTextSplitter
from profiler.text_quality import compute_content_hash, check_freshness


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for a piece of text using character length (~4 chars/token).
    Returns at least 1 for non-empty text.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)


def serialize_record_row(data: Dict[str, Any]) -> str:
    """
    Serialize a structured data row (dict) into a standardized string format:
    "Column: value; Column: value; ..."
    Skips None, NaN, and empty strings.
    Orders keys deterministically with identifiers and department prioritized.
    """
    if not data or not isinstance(data, dict):
        return ""

    def _key_priority(k: str) -> tuple:
        kl = k.lower()
        if "id" in kl:
            return (0, kl)
        if "name" in kl:
            return (1, kl)
        if "department" in kl or "dept" in kl:
            return (2, kl)
        return (3, kl)

    ordered_keys = sorted(data.keys(), key=_key_priority)

    parts = []
    for k in ordered_keys:
        v = data[k]
        if v is None:
            continue
        if isinstance(v, float) and pd.isna(v):
            continue
        v_str = str(v).strip()
        if v_str == "" or v_str.lower() == "nan" or v_str.lower() == "none":
            continue
        parts.append(f"{k}: {v_str}")

    return "; ".join(parts)


def split_document_by_paragraphs(
    content: str,
    min_chunk_size: int = 150,
    max_chunk_size: int = 1200,
) -> List[str]:
    """
    Intelligent paragraph-first chunker:
    1. Splits text on natural double newlines (\\n\\n or \\r\\n\\r\\n).
       Falls back to single newlines if no double newlines exist and text > max_chunk_size.
    2. Merges small adjacent paragraphs/headings (< min_chunk_size) forward
       so headings and short lines stay attached to their body text.
    3. Splits oversized paragraphs (> max_chunk_size) at sentence boundaries
       (. , ! , ? ) so embedding limits are respected without chopping mid-word.
    """
    if not content or not content.strip():
        return []

    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    raw_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]

    # Fallback to single-newline paragraphs for PDFs/docs lacking blank-line spacing
    if len(raw_paragraphs) <= 1 and len(normalized) > max_chunk_size:
        line_paragraphs = [p.strip() for p in normalized.split("\n") if p.strip()]
        if len(line_paragraphs) > 1:
            raw_paragraphs = line_paragraphs

    # Merge short paragraphs/headings (< min_chunk_size) forward
    merged_paragraphs: List[str] = []
    buffer = ""
    for para in raw_paragraphs:
        if buffer:
            candidate = f"{buffer}\n\n{para}"
            if len(candidate) <= max_chunk_size:
                buffer = candidate
            else:
                merged_paragraphs.append(buffer)
                buffer = para
        else:
            buffer = para

        if len(buffer) >= min_chunk_size:
            merged_paragraphs.append(buffer)
            buffer = ""

    if buffer:
        if merged_paragraphs and len(merged_paragraphs[-1]) + len(buffer) + 2 <= max_chunk_size:
            merged_paragraphs[-1] = f"{merged_paragraphs[-1]}\n\n{buffer}"
        else:
            merged_paragraphs.append(buffer)

    # Guardrail: split oversized paragraphs (> max_chunk_size) along sentence boundaries
    final_chunks: List[str] = []
    for para in merged_paragraphs:
        if len(para) <= max_chunk_size:
            final_chunks.append(para)
        else:
            sentences = re.split(r"(?<=[.!?])\s+", para)
            current = ""
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if current and len(current) + len(sent) + 1 <= max_chunk_size:
                    current = f"{current} {sent}"
                elif not current and len(sent) <= max_chunk_size:
                    current = sent
                else:
                    if current:
                        final_chunks.append(current)
                    if len(sent) <= max_chunk_size:
                        current = sent
                    else:
                        splitter = RecursiveCharacterTextSplitter(
                            chunk_size=max_chunk_size,
                            chunk_overlap=0,
                            separators=[" ", ""],
                        )
                        sub_parts = splitter.split_text(sent)
                        final_chunks.extend(sub_parts[:-1])
                        current = sub_parts[-1] if sub_parts else ""
            if current:
                final_chunks.append(current)

    return [c.strip() for c in final_chunks if c and c.strip()]


def split_document_text(
    content: str,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
    strategy: str = "paragraph",
) -> List[str]:
    """
    Split unstructured text content.
    - strategy == 'paragraph' (default): Semantic paragraph-first chunking with
      heading merging and sentence-boundary guardrails.
    - strategy == 'fixed': Legacy fixed-size RecursiveCharacterTextSplitter.
    """
    if not content or not content.strip():
        return []

    if strategy == "paragraph":
        max_size = 1200 if chunk_size == 800 else chunk_size
        min_size = min(150, max(20, max_size // 3))
        return split_document_by_paragraphs(
            content,
            min_chunk_size=min_size,
            max_chunk_size=max_size,
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_text(content)


def chunk_active_source_content(
    source_id: int,
    source_name: Optional[str],
    source_type: str,
    source_version: int,
    documents: List[Any],
    records: List[Any],
    chunk_size: int = 800,
    chunk_overlap: int = 120,
    overrides: Optional[Dict[int, Any]] = None,
    chunk_strategy: str = "paragraph",
    seen_hashes: Optional[set] = None,
    start_chunk_index: int = 0,
) -> List[Dict[str, Any]]:
    """
    Extract and prepare all chunks from active documents and active records
    for a given source and version.

    Rules enforced:
    - Only content with status == 'active' is indexed. Quarantined and excluded content is skipped.
    - Only content matching the specified source_version is indexed.
    - Applies document overrides (published_at, title) if provided.
    - published_at_source set to 'user' if overridden, 'extracted' if from doc, 'unknown' if absent.
    - Freshness recomputed with existing Phase 2 logic.
    - Skip empty or whitespace-only chunks.
    - Skip exact duplicate chunks within this index run (deduplication by content_hash).
    - Unstructured documents: chunked via RecursiveCharacterTextSplitter.
    - Structured records: 1 chunk per row, serialized as "Column: value; Column: value; ...".
    """
    chunks: List[Dict[str, Any]] = []
    if seen_hashes is None:
        seen_hashes = set()
    global_chunk_idx = start_chunk_index

    # 1. Process active documents
    for doc in documents:
        # Strictly verify active status and version
        status = getattr(doc, "status", "active")
        version_no = getattr(doc, "version_no", 1)
        if status != "active" or version_no != source_version:
            continue

        raw_content = getattr(doc, "content", "") or ""
        text_chunks = split_document_text(
            raw_content,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strategy=chunk_strategy,
        )

        doc_id = getattr(doc, "id", None)
        doc_override = overrides.get(doc_id) if (overrides and doc_id is not None) else None

        if doc_override and getattr(doc_override, "title", None) is not None:
            doc_title = doc_override.title
        else:
            doc_title = getattr(doc, "title", None)

        if doc_override and getattr(doc_override, "published_at", None) is not None:
            doc_published_at = doc_override.published_at
            published_at_source = "user"
        elif getattr(doc, "published_at", None) is not None:
            doc_published_at = getattr(doc, "published_at", None)
            published_at_source = "extracted"
        else:
            doc_published_at = None
            published_at_source = "unknown"

        freshness_flag = check_freshness(doc_published_at)["flag"]
        published_at_str = (
            doc_published_at.isoformat()
            if hasattr(doc_published_at, "isoformat")
            else (str(doc_published_at) if doc_published_at else None)
        )

        for sub_idx, chunk_text in enumerate(text_chunks):
            chunk_text = chunk_text.strip()
            if not chunk_text:
                continue

            content_hash = compute_content_hash(chunk_text)
            if content_hash in seen_hashes:
                # Deduplication: skip exact duplicate chunk within this index run
                continue
            seen_hashes.add(content_hash)

            meta = {
                "source_id": source_id,
                "source_name": source_name,
                "source_type": source_type,
                "document_id": doc_id,
                "title": doc_title,
                "url": getattr(doc, "url", None),
                "page_number": getattr(doc, "page_number", None),
                "modality": getattr(doc, "modality", "text"),
                "extraction_confidence": getattr(doc, "extraction_confidence", None),
                "published_at": published_at_str,
                "published_at_source": published_at_source,
                "freshness": freshness_flag,
                "source_version": source_version,
                "chunk_index": global_chunk_idx,
            }

            chunks.append({
                "source_id": source_id,
                "document_id": doc_id,
                "record_id": None,
                "chunk_index": global_chunk_idx,
                "content": chunk_text,
                "content_hash": content_hash,
                "token_estimate": estimate_tokens(chunk_text),
                "metadata": meta,
            })
            global_chunk_idx += 1

    # 2. Process active structured records
    for rec in records:
        # Strictly verify active status and version
        status = getattr(rec, "status", "active")
        version_no = getattr(rec, "version_no", 1)
        if status != "active" or version_no != source_version:
            continue

        raw_data = getattr(rec, "data", {}) or {}
        row_text = serialize_record_row(raw_data)
        row_text = row_text.strip()
        if not row_text:
            continue

        content_hash = compute_content_hash(row_text)
        if content_hash in seen_hashes:
            # Deduplication: skip exact duplicate chunk within this index run
            continue
        seen_hashes.add(content_hash)

        # Retrieve row flags from Phase 3 metadata
        rec_meta = getattr(rec, "metadata_", {}) or {}
        if not isinstance(rec_meta, dict):
            rec_meta = {}
        flags = rec_meta.get("flags", rec_meta)

        meta = {
            "source_id": source_id,
            "source_name": source_name,
            "source_type": source_type,
            "record_id": getattr(rec, "id", None),
            "row_index": getattr(rec, "row_index", None),
            "modality": "structured",
            "published_at": None,
            "published_at_source": "unknown",
            "freshness": "unknown",
            "source_version": source_version,
            "flags": flags,
        }

        chunks.append({
            "source_id": source_id,
            "document_id": None,
            "record_id": getattr(rec, "id", None),
            "chunk_index": global_chunk_idx,
            "content": row_text,
            "content_hash": content_hash,
            "token_estimate": estimate_tokens(row_text),
            "metadata": meta,
        })
        global_chunk_idx += 1

    return chunks
