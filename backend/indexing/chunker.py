"""
indexing/chunker.py — Token-aware, section-preserving, provenance-tagged chunking engine (Phase H3).

Features:
- WordPiece/HF tokenizer-aware splitting guaranteed <= embedder token limit (no silent truncation).
- Contextual chunk headers (document title + heading path) on embedded text while keeping
  clean verbatim source text in Chunk.content for exact citation quoting.
- Markdown table preservation (intact if within token budget, else row-wise split repeating headers).
- Strict section boundaries (`section_id`, `heading_path`) and origin provenance tagging
  (`native_text`, `ocr`, `vlm_caption`, `web_crawl`, `db_record`) + `chunker_version`.
- Row-serialized chunks carry inline `Source` / `Sheet` + column names without needing neighbors.
"""

import hashlib
import os
import re
import threading
from typing import List, Dict, Any, Optional, Tuple
import pandas as pd
from langchain_text_splitters import RecursiveCharacterTextSplitter
import config
from profiler.text_quality import compute_content_hash, check_freshness

VALID_ORIGINS = frozenset({"native_text", "ocr", "vlm_caption", "web_crawl", "db_record"})
DEFAULT_CHUNKER_VERSION = "chunker-v2-tok"
LEGACY_CHUNKER_VERSION = "chunker-v1"

_TOKENIZER_LOCK = threading.Lock()
_TOKENIZER_CACHE: Dict[str, Any] = {}


def get_embedder_max_tokens(model_name: Optional[str] = None) -> int:
    """Return sequence token limit for the configured embedder (default 256 for MiniLM-L6-v2)."""
    name = (model_name or getattr(config, "EMBED_MODEL", "") or "").lower()
    if "bge-m3" in name or "nomic-embed" in name:
        return 8192
    if "e5-" in name or "mpnet" in name or "bge-large" in name or "bge-base" in name or "bge-small" in name:
        return 512
    return int(getattr(config, "EMBED_MAX_TOKENS", 256) or 256)


def get_embedder_tokenizer(model_name: Optional[str] = None):
    """Lazily load and cache the HF tokenizer for exact embedder token counting (None if unavailable offline)."""
    key = model_name or getattr(config, "EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    with _TOKENIZER_LOCK:
        if key in _TOKENIZER_CACHE:
            return _TOKENIZER_CACHE[key]
    tok = None
    offline = os.getenv("HF_HUB_OFFLINE", "0").strip().lower() in ("1", "true", "yes")
    try:
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer
        try:
            tok_path = hf_hub_download(key, "tokenizer.json", local_files_only=True)
        except Exception:
            tok_path = None if offline else hf_hub_download(key, "tokenizer.json")
        if tok_path:
            tok = Tokenizer.from_file(tok_path)
            tok.no_padding()
            tok.no_truncation()
    except Exception:
        tok = None
    if tok is None:
        try:
            from transformers import AutoTokenizer
            try:
                tok = AutoTokenizer.from_pretrained(key, local_files_only=True)
            except Exception:
                if not offline:
                    tok = AutoTokenizer.from_pretrained(key)
        except Exception:
            tok = None
    with _TOKENIZER_LOCK:
        _TOKENIZER_CACHE[key] = tok
    return tok


def count_embedder_tokens(text: str, model_name: Optional[str] = None) -> int:
    """
    Count exact WordPiece/model tokens including CLS/SEP special tokens when HF tokenizer is available;
    otherwise use a conservative subword fallback (+2 special token margin) so chunks never overflow.
    """
    if not text:
        return 0
    tok = get_embedder_tokenizer(model_name)
    if tok is not None:
        try:
            enc = tok.encode(text, add_special_tokens=True) if hasattr(tok, "no_padding") else tok.encode(text, add_special_tokens=True, truncation=False)
            return len(enc.ids) if hasattr(enc, "ids") else len(enc)
        except Exception:
            pass
    # Conservative subword heuristic: splits punctuation, CJK/Devanagari sequences, and long tokens
    words = re.findall(r"[a-zA-Z0-9]+|[\u0900-\u097f]+|[^\s\w]", text)
    sub_count = 0
    for w in words:
        if len(w) <= 6:
            sub_count += 1
        else:
            sub_count += max(2, (len(w) + 4) // 5)
    return max(1, sub_count + 2)


def estimate_tokens(text: str, model_name: Optional[str] = None) -> int:
    """Count/estimate tokens for a piece of text."""
    return count_embedder_tokens(text, model_name=model_name)


def derive_chunk_provenance(
    *,
    doc: Any = None,
    record: Any = None,
    source_type: str = "file",
) -> Dict[str, Any]:
    """
    Compute canonical origin provenance (`native_text` | `ocr` | `vlm_caption` | `web_crawl` | `db_record`),
    normalized 0..1 confidence, and low_trust flag.
    """
    if record is not None:
        return {"origin": "db_record", "origin_confidence": None, "low_trust": False}

    modality = str(getattr(doc, "modality", "text") or "text").strip().lower() if doc is not None else "text"
    meta = getattr(doc, "metadata_", None) if doc is not None else None
    if not isinstance(meta, dict):
        meta = {}
    explicit_origin = str(meta.get("origin") or "").strip().lower()

    if explicit_origin in VALID_ORIGINS:
        origin = explicit_origin
    elif modality in ("vlm_caption", "image_caption", "caption", "diagram_caption"):
        origin = "vlm_caption"
    elif modality in ("ocr", "ocr_low_confidence"):
        origin = "ocr"
    elif modality in ("web", "web_crawl") or (source_type or "").lower() in ("web", "url", "sitemap"):
        origin = "web_crawl"
    else:
        origin = "native_text"

    raw_conf = getattr(doc, "extraction_confidence", None) if doc is not None else None
    if raw_conf is None and meta.get("extraction_confidence") is not None:
        raw_conf = meta.get("extraction_confidence")
    norm_conf: Optional[float] = None
    if raw_conf is not None:
        try:
            cf = float(raw_conf)
            if cf > 1.0:
                cf = cf / 100.0
            norm_conf = round(max(0.0, min(1.0, cf)), 4)
        except Exception:
            norm_conf = None

    low_trust = (
        origin == "vlm_caption"
        or (origin == "ocr" and (modality == "ocr_low_confidence" or (norm_conf is not None and norm_conf < 0.70)))
    )
    return {"origin": origin, "origin_confidence": norm_conf, "low_trust": bool(low_trust)}


def serialize_record_row(
    data: Dict[str, Any],
    source_name: Optional[str] = None,
    sheet_name: Optional[str] = None,
) -> str:
    """
    Serialize a structured data row (dict) into a standardized string format:
    "Column: value; Column: value; ..."
    When source_name/sheet_name are given (H3 row chunking), prepends inline source/sheet
    provenance so every row chunk is self-contained without neighbor enrichment.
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

    if not parts:
        return ""

    prefix = []
    if source_name:
        prefix.append(f"Source: {source_name}")
    if sheet_name:
        prefix.append(f"Sheet: {sheet_name}")

    return "; ".join(prefix + parts)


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


_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$")


def _build_contextual_header(doc_title: Optional[str], heading_path: Optional[str]) -> str:
    parts = []
    if doc_title and doc_title.strip():
        parts.append(f"Document: {doc_title.strip()}")
    if heading_path and heading_path.strip():
        parts.append(f"Section: {heading_path.strip()}")
    return f"[{' | '.join(parts)}]\n" if parts else ""


def _trim_to_token_budget(text: str, max_tokens: int, embed_model: Optional[str] = None) -> List[str]:
    """Split text deterministically so every emitted piece fits within max_tokens."""
    if not text or not text.strip():
        return []
    if count_embedder_tokens(text, embed_model) <= max_tokens:
        return [text.strip()]

    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    out: List[str] = []
    buf = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        cand = f"{buf} {sent}".strip() if buf else sent
        if count_embedder_tokens(cand, embed_model) <= max_tokens:
            buf = cand
        else:
            if buf:
                out.append(buf)
                buf = ""
            if count_embedder_tokens(sent, embed_model) <= max_tokens:
                buf = sent
            else:
                # Word-level binary-like safe pack if single sentence exceeds token limit
                words = sent.split()
                cur_words: List[str] = []
                for w in words:
                    test = " ".join(cur_words + [w])
                    if count_embedder_tokens(test, embed_model) <= max_tokens:
                        cur_words.append(w)
                    else:
                        if cur_words:
                            out.append(" ".join(cur_words))
                            cur_words = [w]
                        else:
                            # Single pathological unbroken token -> char slice
                            step = max(16, max_tokens * 2)
                            for i in range(0, len(w), step):
                                out.append(w[i:i + step])
                            cur_words = []
                if cur_words:
                    buf = " ".join(cur_words)
    if buf:
        out.append(buf)
    return out


def _split_markdown_table_blocks(
    table_lines: List[str],
    max_tokens: int,
    embed_model: Optional[str] = None,
) -> List[str]:
    """Keep a Markdown pipe table intact if <= max_tokens, else split row-wise repeating headers."""
    full_table = "\n".join(table_lines).strip()
    if count_embedder_tokens(full_table, embed_model) <= max_tokens:
        return [full_table]

    has_sep = len(table_lines) >= 2 and bool(_TABLE_SEP_RE.match(table_lines[1]))
    header_block = table_lines[:2] if has_sep else table_lines[:1]
    data_rows = table_lines[2:] if has_sep else table_lines[1:]
    if not data_rows:
        return _trim_to_token_budget(full_table, max_tokens, embed_model)

    chunks: List[str] = []
    cur_rows: List[str] = []
    for row in data_rows:
        cand_lines = header_block + cur_rows + [row]
        cand_text = "\n".join(cand_lines)
        if count_embedder_tokens(cand_text, embed_model) <= max_tokens:
            cur_rows.append(row)
        else:
            if cur_rows:
                chunks.append("\n".join(header_block + cur_rows))
                cur_rows = [row]
            else:
                # Even single row + header exceeds budget -> emit alone or trim
                single = "\n".join(header_block + [row])
                if count_embedder_tokens(single, embed_model) <= max_tokens:
                    chunks.append(single)
                else:
                    chunks.extend(_trim_to_token_budget(single, max_tokens, embed_model))
    if cur_rows:
        chunks.append("\n".join(header_block + cur_rows))
    return chunks


def _tail_overlap_text(text: str, overlap_tokens: int, embed_model: Optional[str] = None) -> str:
    if overlap_tokens <= 0 or not text:
        return ""
    words = text.split()
    if not words:
        return ""
    chosen: List[str] = []
    for w in reversed(words):
        cand = " ".join([w] + chosen)
        if count_embedder_tokens(cand, embed_model) <= overlap_tokens:
            chosen.insert(0, w)
        else:
            break
    return " ".join(chosen)


def split_document_sections_token_aware(
    content: str,
    *,
    doc_id: Optional[int] = None,
    doc_title: Optional[str] = None,
    max_tokens: int = 200,
    overlap_tokens: int = 30,
    embed_model: Optional[str] = None,
    explicit_section_id: Optional[str] = None,
    explicit_heading_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Split unstructured document text into sections -> tables/paragraphs constrained strictly
    below the embedder's token limit, preserving headings, contextual chunk headers on
    embedded text, and intra-section overlap only.
    """
    if not content or not content.strip():
        return []

    embed_limit = get_embedder_max_tokens(embed_model)
    safe_target_tokens = min(max_tokens, max(32, embed_limit - 16))
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    # 1. Segment into sections with deterministic section_id + heading_path, separating tables vs prose
    sections: List[Dict[str, Any]] = []
    heading_stack: List[Tuple[int, str]] = []
    cur_sec_idx = 0
    cur_heading_path = explicit_heading_path or ""
    cur_blocks: List[Tuple[str, List[str]]] = []  # ("table" | "prose", lines)
    cur_mode: Optional[str] = None
    cur_buf: List[str] = []

    def _flush_block():
        nonlocal cur_mode, cur_buf
        if cur_buf and cur_mode:
            text_check = "\n".join(cur_buf).strip()
            if text_check:
                cur_blocks.append((cur_mode, list(cur_buf)))
        cur_mode = None
        cur_buf = []

    def _flush_section():
        nonlocal cur_sec_idx
        _flush_block()
        if cur_blocks:
            hp = cur_heading_path or (doc_title or "")
            sid = explicit_section_id or (
                f"doc{doc_id or 0}_sec_{cur_sec_idx}_{hashlib.sha1(hp.encode('utf-8')).hexdigest()[:8]}"
            )
            sections.append({
                "section_id": sid,
                "heading_path": hp,
                "blocks": list(cur_blocks),
            })
            cur_blocks.clear()
            cur_sec_idx += 1

    for ln in lines:
        m = _MD_HEADING_RE.match(ln.strip())
        if m:
            _flush_section()
            lvl = len(m.group(1))
            htext = m.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= lvl:
                heading_stack.pop()
            heading_stack.append((lvl, htext))
            cur_heading_path = " > ".join(h for _, h in heading_stack)
            # Keep heading line attached to the first prose block of the new section
            cur_mode = "prose"
            cur_buf = [ln.strip()]
            continue

        is_table_ln = bool(_TABLE_ROW_RE.match(ln))
        if is_table_ln:
            if cur_mode == "prose":
                _flush_block()
            cur_mode = "table"
            cur_buf.append(ln.rstrip())
        else:
            if cur_mode == "table":
                _flush_block()
            if not ln.strip():
                _flush_block()
            else:
                if cur_mode != "prose":
                    cur_mode = "prose"
                    cur_buf = []
                cur_buf.append(ln.rstrip())

    _flush_section()

    # 2. Emit token-capped chunks within each section (overlap never crosses section boundary)
    emitted: List[Dict[str, Any]] = []
    for sec in sections:
        sid = sec["section_id"]
        hpath = sec["heading_path"]
        header_prefix = _build_contextual_header(doc_title, hpath)
        header_tokens = count_embedder_tokens(header_prefix, embed_model) if header_prefix else 0
        # Reserve space for header prefix + [CLS]/[SEP] so embedded_content <= embed_limit ALWAYS holds
        body_budget = min(safe_target_tokens, max(24, embed_limit - header_tokens - 4))

        prose_accum = ""
        last_prose_chunk = ""

        def _append_chunk(body_text: str, is_table: bool = False):
            clean_body = body_text.strip()
            if not clean_body:
                return
            emb_text = f"{header_prefix}{clean_body}" if header_prefix else clean_body
            # Final hard safety guard: guarantee zero silent embedder truncation
            if count_embedder_tokens(emb_text, embed_model) > embed_limit:
                parts = _trim_to_token_budget(clean_body, max(16, embed_limit - header_tokens - 4), embed_model)
                for p in parts:
                    e_p = f"{header_prefix}{p}" if header_prefix else p
                    emitted.append({
                        "content": p,
                        "embedded_content": e_p,
                        "section_id": sid,
                        "heading_path": hpath or None,
                        "token_estimate": count_embedder_tokens(p, embed_model),
                        "embed_tokens": count_embedder_tokens(e_p, embed_model),
                        "is_table": is_table,
                    })
                return
            emitted.append({
                "content": clean_body,
                "embedded_content": emb_text,
                "section_id": sid,
                "heading_path": hpath or None,
                "token_estimate": count_embedder_tokens(clean_body, embed_model),
                "embed_tokens": count_embedder_tokens(emb_text, embed_model),
                "is_table": is_table,
            })

        min_merge_tokens = min(35, max(12, body_budget // 3))

        def _emit_prose_block(text_block: str, with_split_overlap: bool = True):
            parts = _trim_to_token_budget(text_block, body_budget, embed_model)
            prev_part = ""
            for p_idx, p in enumerate(parts):
                final_p = p
                if with_split_overlap and p_idx > 0 and overlap_tokens > 0 and prev_part:
                    ov = _tail_overlap_text(prev_part, min(overlap_tokens, body_budget // 3), embed_model)
                    cand_ov = f"{ov} {p}".strip() if ov else p
                    if ov and count_embedder_tokens(cand_ov, embed_model) <= body_budget:
                        final_p = cand_ov
                _append_chunk(final_p, is_table=False)
                prev_part = p

        def _flush_prose():
            nonlocal prose_accum
            if not prose_accum.strip():
                prose_accum = ""
                return
            _emit_prose_block(prose_accum, with_split_overlap=True)
            prose_accum = ""

        for blk_type, blk_lines in sec["blocks"]:
            if blk_type == "table":
                _flush_prose()
                for tbl_chunk in _split_markdown_table_blocks(blk_lines, body_budget, embed_model):
                    _append_chunk(tbl_chunk, is_table=True)
            else:
                para = "\n".join(blk_lines).strip()
                if not para:
                    continue
                if prose_accum:
                    cand = f"{prose_accum}\n\n{para}"
                    if count_embedder_tokens(cand, embed_model) <= body_budget:
                        prose_accum = cand
                    else:
                        _flush_prose()
                        prose_accum = para
                else:
                    prose_accum = para

                if count_embedder_tokens(prose_accum, embed_model) >= min_merge_tokens:
                    _flush_prose()

        _flush_prose()

    return emitted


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
    chunker_version: str = DEFAULT_CHUNKER_VERSION,
    embed_model: Optional[str] = None,
    max_tokens: Optional[int] = None,
    overlap_tokens: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Extract and prepare all chunks from active documents and active records
    for a given source and version.

    Phase H3 upgrades (`chunker_version='chunker-v2-tok'`):
    - Token-aware section + table splitting strictly below the embedder's token limit.
    - Contextual chunk headers (`title + heading_path`) placed in `embedded_content`.
    - `section_id`, `heading_path`, `source_version`, `origin`, `origin_confidence`,
      `chunker_version` recorded on every chunk.
    - Structured rows carry inline `Source` / `Sheet` + column names and `origin='db_record'`.
    Legacy `chunker_version='chunker-v1'` / `chunk_strategy='fixed'` remain available for A/B.
    """
    chunks: List[Dict[str, Any]] = []
    if seen_hashes is None:
        seen_hashes = set()
    global_chunk_idx = start_chunk_index
    use_token_aware = (chunker_version != LEGACY_CHUNKER_VERSION) and (chunk_strategy != "fixed")

    # 1. Process active documents
    for doc in documents:
        status = getattr(doc, "status", "active")
        version_no = getattr(doc, "version_no", 1)
        if status != "active" or version_no != source_version:
            continue

        raw_content = getattr(doc, "content", "") or ""
        doc_id = getattr(doc, "id", None)
        doc_meta = getattr(doc, "metadata_", None)
        if not isinstance(doc_meta, dict):
            doc_meta = {}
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
        prov = derive_chunk_provenance(doc=doc, source_type=source_type)

        if use_token_aware:
            tok_cap = max_tokens if max_tokens is not None else (
                min(int(getattr(config, "CHUNK_MAX_TOKENS", 200)), max(32, chunk_size // 4))
                if chunk_size and chunk_size < 400
                else int(getattr(config, "CHUNK_MAX_TOKENS", 200))
            )
            ov_cap = overlap_tokens if overlap_tokens is not None else int(getattr(config, "CHUNK_OVERLAP_TOKENS", 30))
            chunk_specs = split_document_sections_token_aware(
                raw_content,
                doc_id=doc_id,
                doc_title=doc_title,
                max_tokens=tok_cap,
                overlap_tokens=ov_cap,
                embed_model=embed_model,
                explicit_section_id=doc_meta.get("section_id"),
                explicit_heading_path=doc_meta.get("heading_path"),
            )
            effective_cv = DEFAULT_CHUNKER_VERSION
        else:
            legacy_texts = split_document_text(
                raw_content,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                strategy=chunk_strategy,
            )
            chunk_specs = [
                {
                    "content": t,
                    "embedded_content": t,
                    "section_id": doc_meta.get("section_id"),
                    "heading_path": doc_meta.get("heading_path"),
                    "token_estimate": count_embedder_tokens(t, embed_model),
                    "embed_tokens": count_embedder_tokens(t, embed_model),
                    "is_table": False,
                }
                for t in legacy_texts
            ]
            effective_cv = LEGACY_CHUNKER_VERSION

        for spec in chunk_specs:
            chunk_text = (spec.get("content") or "").strip()
            if not chunk_text:
                continue

            content_hash = compute_content_hash(chunk_text)
            if content_hash in seen_hashes:
                continue
            seen_hashes.add(content_hash)

            emb_text = spec.get("embedded_content") or chunk_text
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
                "origin": prov["origin"],
                "origin_confidence": prov["origin_confidence"],
                "low_trust": prov["low_trust"],
                "section_id": spec.get("section_id"),
                "heading_path": spec.get("heading_path"),
                "chunker_version": effective_cv,
                "embed_tokens": spec.get("embed_tokens"),
                "is_table": bool(spec.get("is_table", False)),
                "embedded_content": emb_text if emb_text != chunk_text else None,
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
                "embedded_content": emb_text,
                "content_hash": content_hash,
                "token_estimate": spec["token_estimate"],
                "source_version": source_version,
                "section_id": spec.get("section_id"),
                "heading_path": spec.get("heading_path"),
                "origin": prov["origin"],
                "origin_confidence": prov["origin_confidence"],
                "chunker_version": effective_cv,
                "metadata": meta,
            })
            global_chunk_idx += 1

    # 2. Process active structured records
    for rec in records:
        status = getattr(rec, "status", "active")
        version_no = getattr(rec, "version_no", 1)
        if status != "active" or version_no != source_version:
            continue

        raw_data = getattr(rec, "data", {}) or {}
        rec_meta = getattr(rec, "metadata_", {}) or {}
        if not isinstance(rec_meta, dict):
            rec_meta = {}
        sheet_name = rec_meta.get("sheet_name") or rec_meta.get("sheet")

        row_text = serialize_record_row(
            raw_data,
            source_name=source_name if chunker_version != LEGACY_CHUNKER_VERSION else None,
            sheet_name=sheet_name if chunker_version != LEGACY_CHUNKER_VERSION else None,
        ).strip()
        if not row_text:
            continue

        content_hash = compute_content_hash(row_text)
        if content_hash in seen_hashes:
            continue
        seen_hashes.add(content_hash)

        flags = rec_meta.get("flags", rec_meta)
        prov = derive_chunk_provenance(record=rec, source_type=source_type)
        effective_cv = LEGACY_CHUNKER_VERSION if chunker_version == LEGACY_CHUNKER_VERSION else DEFAULT_CHUNKER_VERSION
        row_tokens = count_embedder_tokens(row_text, embed_model)

        meta = {
            "source_id": source_id,
            "source_name": source_name,
            "source_type": source_type,
            "sheet_name": sheet_name,
            "record_id": getattr(rec, "id", None),
            "row_index": getattr(rec, "row_index", None),
            "modality": "structured",
            "origin": prov["origin"],
            "origin_confidence": prov["origin_confidence"],
            "low_trust": False,
            "section_id": None,
            "heading_path": None,
            "chunker_version": effective_cv,
            "embed_tokens": row_tokens,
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
            "embedded_content": row_text,
            "content_hash": content_hash,
            "token_estimate": row_tokens,
            "source_version": source_version,
            "section_id": None,
            "heading_path": None,
            "origin": prov["origin"],
            "origin_confidence": prov["origin_confidence"],
            "chunker_version": effective_cv,
            "metadata": meta,
        })
        global_chunk_idx += 1

    return chunks
