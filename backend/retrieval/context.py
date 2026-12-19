"""
retrieval/context.py — Phase H3 Context Assembly: Section-Aware Neighbors,
Small-to-Big Parent Expansion, Provenance Weighting, Budget Cap, and Ordering.

Addresses:
- F3: Eliminates neighbor leakage across structured rows, section_id boundaries,
  page/document boundaries, and SourceVersions. Marks expanded context strictly
  `context_only` (non-citable, uncounted by the gate).
- F8 (partial): Surfaces chunk origin provenance and low-trust weighting for OCR/VLM.
- F9 (partial): Coordinates token-aware chunking config (`chunker_version`) &
  lost-in-the-middle U-shaped ordering.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel
from sqlalchemy.orm import Session

import config
from indexing.chunker import count_embedder_tokens
from indexing.injection_detector import is_chunk_quarantined

logger = logging.getLogger(__name__)


class ContextConfig(BaseModel):
    chunker_version: str = "chunker-v2-tok"   # chunker-v2-tok | chunker-v1
    max_chunk_tokens: int = 200
    overlap_tokens: int = 30
    neighbor_mode: str = "section_aware"     # section_aware | legacy_blind
    small_to_big_max_siblings: int = 2
    max_neighbor_chars: int = 600
    context_token_budget: int = 2800
    lost_in_middle_reorder: bool = True
    provenance_gate_weighting: bool = True
    low_trust_weight: float = 0.85
    low_trust_weight_calibration: str = "unmeasured_default"
    max_k: int = 5


def resolve_context_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[ContextConfig] = None,
) -> ContextConfig:
    """Resolve ContextConfig from explicit override, eval variant, PipelineConfig.spec, or defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_legacy_baseline = False
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("context"), dict):
            raw.update(spec["context"])
        if getattr(pipeline_cfg, "kind", None) == "baseline" and "context" not in spec:
            is_legacy_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("context"), dict):
            raw.update(variant["context"])
        for k in (
            "chunker_version",
            "neighbor_mode",
            "lost_in_middle_reorder",
            "provenance_gate_weighting",
            "context_token_budget",
            "max_k",
        ):
            if k in variant:
                raw[k] = variant[k]

    if is_legacy_baseline and not raw:
        return ContextConfig(
            chunker_version="chunker-v1",
            neighbor_mode="legacy_blind",
            lost_in_middle_reorder=False,
            provenance_gate_weighting=False,
            low_trust_weight=1.0,
        )

    return ContextConfig(
        chunker_version=str(raw.get("chunker_version", getattr(config, "CHUNKER_VERSION", "chunker-v2-tok"))),
        max_chunk_tokens=int(raw.get("max_chunk_tokens", getattr(config, "CHUNK_MAX_TOKENS", 200))),
        overlap_tokens=int(raw.get("overlap_tokens", getattr(config, "CHUNK_OVERLAP_TOKENS", 30))),
        neighbor_mode=str(raw.get("neighbor_mode", getattr(config, "NEIGHBOR_MODE", "section_aware"))).strip().lower(),
        small_to_big_max_siblings=max(0, int(raw.get("small_to_big_max_siblings", 2))),
        max_neighbor_chars=max(100, int(raw.get("max_neighbor_chars", 600))),
        context_token_budget=max(200, int(raw.get("context_token_budget", getattr(config, "CONTEXT_TOKEN_BUDGET", 2800)))),
        lost_in_middle_reorder=bool(raw.get("lost_in_middle_reorder", getattr(config, "LOST_IN_MIDDLE_REORDER", True))),
        provenance_gate_weighting=bool(raw.get("provenance_gate_weighting", getattr(config, "PROVENANCE_GATE_WEIGHTING", True))),
        low_trust_weight=float(raw.get("low_trust_weight", getattr(config, "LOW_TRUST_ORIGIN_WEIGHT", 0.85))),
        low_trust_weight_calibration=str(raw.get("low_trust_weight_calibration", "unmeasured_default")),
        max_k=max(1, int(raw.get("max_k", getattr(config, "TOP_K", 5)))),
    )


def is_row_chunk(chunk: Any) -> bool:
    """Return True for CSV/XLSX/DB row-serialized chunks that MUST NEVER expand neighbors."""
    if isinstance(chunk, dict):
        if chunk.get("record_id") is not None:
            return True
        origin = (chunk.get("origin") or (chunk.get("metadata") or {}).get("origin") or "").lower()
        mod = ((chunk.get("metadata") or {}).get("modality") or "").lower()
        if origin == "db_record" or mod in ("structured", "record", "table_row"):
            return True
        return False
    # ORM Chunk row
    if getattr(chunk, "record_id", None) is not None:
        return True
    origin = (getattr(chunk, "origin", None) or "").lower()
    meta = getattr(chunk, "metadata_", None)
    if not isinstance(meta, dict):
        meta = {}
    mod = (meta.get("modality") or "").lower()
    return origin == "db_record" or (meta.get("origin") or "").lower() == "db_record" or mod in ("structured", "record", "table_row")


def get_chunk_origin_info(chunk: Dict[str, Any]) -> Dict[str, Any]:
    """Extract origin, normalized confidence, and low_trust flag cleanly for retrieved dicts."""
    meta = chunk.get("metadata") if isinstance(chunk.get("metadata"), dict) else {}
    origin = (chunk.get("origin") or meta.get("origin") or "").strip().lower()
    modality = (meta.get("modality") or "").strip().lower()

    if not origin:
        if chunk.get("record_id") is not None or modality == "structured":
            origin = "db_record"
        elif modality in ("vlm_caption", "image_caption", "caption", "diagram_caption"):
            origin = "vlm_caption"
        elif modality in ("ocr", "ocr_low_confidence"):
            origin = "ocr"
        elif modality in ("web", "web_crawl") or (meta.get("source_type") or "").lower() in ("web", "url", "sitemap"):
            origin = "web_crawl"
        else:
            origin = "native_text"

    conf = chunk.get("origin_confidence")
    if conf is None:
        conf = meta.get("origin_confidence")
    if conf is None:
        conf = meta.get("extraction_confidence")
    norm_conf: Optional[float] = None
    if conf is not None:
        try:
            cf = float(conf)
            if cf > 1.0:
                cf = cf / 100.0
            norm_conf = round(max(0.0, min(1.0, cf)), 4)
        except Exception:
            norm_conf = None

    low_trust = bool(
        meta.get("low_trust")
        or origin == "vlm_caption"
        or (origin == "ocr" and (modality == "ocr_low_confidence" or (norm_conf is not None and norm_conf < 0.70)))
    )
    return {"origin": origin, "confidence": norm_conf, "low_trust": low_trust}


def reorder_lost_in_middle(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Mitigate lost-in-the-middle attention degradation by placing the highest-ranked
    chunks at the beginning and end of the context window, and weakest chunks in the middle.
    For [0, 1, 2, 3, 4] -> [0, 2, 4, 3, 1].
    """
    n = len(chunks)
    if n <= 2:
        return list(chunks)

    front: List[Dict[str, Any]] = []
    back: List[Dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        if idx % 2 == 0:
            front.append(ch)
        else:
            back.append(ch)
    back.reverse()
    return front + back


def _trim_neighbor_text(text: str, max_chars: int, from_end: bool = False) -> str:
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return clean
    if from_end:
        return "..." + clean[-max_chars:]
    return clean[:max_chars] + "..."


def assemble_context_chunks(
    db: Optional[Session],
    chunks: List[Dict[str, Any]],
    *,
    ctx_cfg: Optional[ContextConfig] = None,
    max_neighbor_chars: Optional[int] = None,
    max_chunks: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Assemble final prompt chunks with:
    1. Boundary-safe neighbor / parent-section expansion (disabled for row chunks; strictly
       scoped to same section_id / document_id / source_version; marked context_only & non-citable).
    2. Optional lost-in-the-middle reordering (best at start & end, weaker in center).
    3. Hard total-token budget enforcement (drops lowest-utility context_only blocks first,
       then trims/drops lowest-ranked tail chunks if needed), reporting truncation stats.
    """
    cfg = ctx_cfg or resolve_context_config()
    char_cap = max_neighbor_chars if max_neighbor_chars is not None else cfg.max_neighbor_chars
    chunk_cap = max_chunks if max_chunks is not None else cfg.max_k
    selected = list(chunks[:chunk_cap])
    original_rank_order = [c.get("chunk_id") for c in selected]

    # Clear stale neighbor fields when DB re-expands them; preserve caller-provided fields when db is None
    if db is not None:
        for c in selected:
            c.pop("prev_context", None)
            c.pop("next_context", None)
            c.pop("context_only_blocks", None)
            c.pop("enrichment_chunk_ids", None)

    # 1. Neighbor / Small-to-Big Section Expansion
    if db is not None and selected:
        try:
            from db import Chunk

            primary_ids = {c["chunk_id"] for c in selected if c.get("chunk_id") is not None}
            if primary_ids:
                matched_rows = db.query(Chunk).filter(Chunk.id.in_(list(primary_ids))).all()
                row_by_id = {r.id: r for r in matched_rows}

                if cfg.neighbor_mode == "legacy_blind":
                    _apply_legacy_neighbors(db, selected, row_by_id, char_cap)
                else:
                    _apply_section_aware_neighbors(
                        db,
                        selected,
                        row_by_id,
                        primary_ids=primary_ids,
                        max_siblings=cfg.small_to_big_max_siblings,
                        char_cap=char_cap,
                    )
        except Exception as exc:
            logger.debug("Context neighbor assembly skipped: %s", exc)

    # 2. Lost-in-the-middle reordering (applied after preserving relevance ranks)
    reordered = False
    if cfg.lost_in_middle_reorder and len(selected) > 2:
        # Rank list by incoming retrieval order (lowest numerical rank = best)
        ranked = sorted(selected, key=lambda x: (x.get("rank", 9999), x.get("chunk_id", 0)))
        selected = reorder_lost_in_middle(ranked)
        reordered = True

    # 3. Enforce hard context_token_budget
    # Rank by relevance descending so lowest-ranked chunks shed context_only / get trimmed first
    relevance_order = sorted(
        range(len(selected)),
        key=lambda i: (selected[i].get("rank", 9999), i),
    )

    def _chunk_total_tokens(c: Dict[str, Any]) -> int:
        parts = [c.get("content") or ""]
        for b in c.get("context_only_blocks") or []:
            parts.append(b.get("text") or "")
        if not c.get("context_only_blocks"):
            if c.get("prev_context"):
                parts.append(c["prev_context"])
            if c.get("next_context"):
                parts.append(c["next_context"])
        return count_embedder_tokens("\n".join(parts))

    def _total_budget_tokens(items: List[Dict[str, Any]]) -> int:
        return sum(_chunk_total_tokens(c) for c in items)

    budget = cfg.context_token_budget
    total_tokens = _total_budget_tokens(selected)
    dropped_neighbors = 0
    dropped_neighbor_ids: List[int] = []
    trimmed_chunk_ids: List[int] = []
    dropped_chunk_ids: List[int] = []
    truncated = False

    # Pass A: shed context_only neighbors starting from lowest-ranked chunk
    if total_tokens > budget:
        for idx in reversed(relevance_order):
            if total_tokens <= budget:
                break
            c = selected[idx]
            had_ctx = bool(c.get("context_only_blocks") or c.get("prev_context") or c.get("next_context"))
            if had_ctx:
                enr_ids = list(c.get("enrichment_chunk_ids") or [])
                dropped_neighbor_ids.extend(enr_ids)
                dropped_neighbors += max(1, len(enr_ids))
                c.pop("context_only_blocks", None)
                c.pop("prev_context", None)
                c.pop("next_context", None)
                c["enrichment_chunk_ids"] = []
                truncated = True
                total_tokens = _total_budget_tokens(selected)

    # Pass B: drop weakest middle/tail chunks beyond rank 1 if still over budget
    if total_tokens > budget:
        keep_flags = [True] * len(selected)
        for idx in reversed(relevance_order):
            if total_tokens <= budget:
                break
            if sum(1 for k in keep_flags if k) <= 1:
                break
            keep_flags[idx] = False
            dropped_chunk_ids.append(selected[idx].get("chunk_id"))
            truncated = True
            total_tokens = sum(_chunk_total_tokens(selected[i]) for i in range(len(selected)) if keep_flags[i])
        selected = [selected[i] for i in range(len(selected)) if keep_flags[i]]

    # Pass C: if single remaining chunk still exceeds hard token budget, trim its content cleanly
    if selected and total_tokens > budget:
        c0 = selected[0]
        words = (c0.get("content") or "").split()
        kept_words: List[str] = []
        for w in words:
            cand = " ".join(kept_words + [w])
            if count_embedder_tokens(cand) <= max(64, budget):
                kept_words.append(w)
            else:
                break
        if kept_words:
            c0["content"] = " ".join(kept_words) + " ..."
        else:
            c0["content"] = (c0.get("content") or "")[: budget * 3] + " ..."
        trimmed_chunk_ids.append(c0.get("chunk_id"))
        truncated = True
        total_tokens = _total_budget_tokens(selected)

    stats = {
        "neighbor_mode": cfg.neighbor_mode,
        "reordered": reordered,
        "original_rank_order": original_rank_order,
        "prompt_order": [c.get("chunk_id") for c in selected],
        "budget_tokens": budget,
        "total_tokens": total_tokens,
        "truncated": truncated,
        "dropped_neighbors": dropped_neighbors,
        "dropped_neighbor_chunk_ids": dropped_neighbor_ids,
        "trimmed_chunk_ids": trimmed_chunk_ids,
        "dropped_chunk_ids": dropped_chunk_ids,
    }
    return selected, stats


def _apply_legacy_neighbors(
    db: Session,
    chunks: List[Dict[str, Any]],
    row_by_id: Dict[int, Any],
    char_cap: int,
) -> None:
    """Legacy F3 behavior kept behind PipelineConfig for A/B comparison."""
    from db import Chunk

    needed = []
    for c in chunks:
        row = row_by_id.get(c.get("chunk_id"))
        if not row or row.document_id is None or row.record_id is not None:
            continue
        needed.append((row.index_run_id, row.document_id, row.chunk_index))
    if not needed:
        return
    run_ids = list({r for r, _, _ in needed})
    doc_ids = list({d for _, d, _ in needed})
    idxs = {i + d for _, _, i in needed for d in (-1, 1) if i + d >= 0}
    if not idxs:
        return
    neighbor_rows = (
        db.query(Chunk)
        .filter(Chunk.index_run_id.in_(run_ids), Chunk.document_id.in_(doc_ids), Chunk.chunk_index.in_(list(idxs)))
        .all()
    )
    nmap = {
        (n.index_run_id, n.document_id, n.chunk_index): (n.id, n.content)
        for n in neighbor_rows
        if not is_chunk_quarantined(n)
    }
    for c in chunks:
        row = row_by_id.get(c.get("chunk_id"))
        if not row or row.document_id is None or row.record_id is not None:
            continue
        added_ids = []
        blocks = []
        prev_p = nmap.get((row.index_run_id, row.document_id, row.chunk_index - 1))
        next_p = nmap.get((row.index_run_id, row.document_id, row.chunk_index + 1))
        if prev_p and prev_p[1]:
            txt = _trim_neighbor_text(prev_p[1], char_cap, from_end=True)
            c["prev_context"] = txt
            blocks.append({"position": "before", "chunk_id": prev_p[0], "text": f"[Context before]: {txt}"})
            added_ids.append(prev_p[0])
        if next_p and next_p[1]:
            txt = _trim_neighbor_text(next_p[1], char_cap, from_end=False)
            c["next_context"] = txt
            blocks.append({"position": "after", "chunk_id": next_p[0], "text": f"[Context after]: {txt}"})
            added_ids.append(next_p[0])
        if added_ids:
            c["enrichment_chunk_ids"] = added_ids
        if blocks:
            c["context_only_blocks"] = blocks


def _apply_section_aware_neighbors(
    db: Session,
    chunks: List[Dict[str, Any]],
    row_by_id: Dict[int, Any],
    *,
    primary_ids: set,
    max_siblings: int,
    char_cap: int,
) -> None:
    """
    Boundary-safe expansion:
    - Strictly skips ALL row-serialized chunks (is_row_chunk == True).
    - Requires identical (index_run_id, source_id, source_version).
    - Small-to-big parent section expansion when section_id exists (stays within section_id).
    - Adjacency fallback (chunk_index ± 1) only when BOTH chunks share same document_id,
      same source_version, and empty/matching section_id (never crosses sections or page groups).
    """
    from db import Chunk

    if max_siblings <= 0:
        return

    prose_items = []
    for c in chunks:
        if is_row_chunk(c):
            continue
        row = row_by_id.get(c.get("chunk_id"))
        if not row or is_row_chunk(row) or row.document_id is None:
            continue
        prose_items.append((c, row))

    if not prose_items:
        return

    run_ids = list({r.index_run_id for _, r in prose_items})
    doc_ids = list({r.document_id for _, r in prose_items if r.document_id is not None})
    sec_ids = list({
        (r.section_id or ((r.metadata_ or {}).get("section_id") if isinstance(r.metadata_, dict) else None))
        for _, r in prose_items
        if (r.section_id or ((r.metadata_ or {}).get("section_id") if isinstance(r.metadata_, dict) else None))
    })

    # Query candidate neighbors: either matching non-null section_id OR same document_id
    from sqlalchemy import or_
    filters = [Chunk.index_run_id.in_(run_ids), Chunk.record_id.is_(None), Chunk.document_id.isnot(None)]
    if sec_ids:
        filters.append(or_(Chunk.section_id.in_(sec_ids), Chunk.document_id.in_(doc_ids)))
    else:
        filters.append(Chunk.document_id.in_(doc_ids))

    cand_rows = (
        db.query(Chunk)
        .filter(*filters)
        .order_by(Chunk.chunk_index.asc())
        .all()
    )
    cand_rows = [r for r in cand_rows if not is_row_chunk(r) and not is_chunk_quarantined(r)]

    def _eff_ver(r: Any) -> int:
        v = getattr(r, "source_version", None)
        if v is not None:
            return int(v)
        m = getattr(r, "metadata_", None)
        if isinstance(m, dict) and m.get("source_version") is not None:
            return int(m["source_version"])
        return 1

    def _eff_sec(r: Any) -> Optional[str]:
        s = getattr(r, "section_id", None)
        if s:
            return str(s)
        m = getattr(r, "metadata_", None)
        if isinstance(m, dict) and m.get("section_id"):
            return str(m["section_id"])
        return None

    # Index by (index_run_id, source_id, source_version, section_id) for small-to-big lookup
    by_section: Dict[Tuple[int, int, int, str], List[Any]] = {}
    by_doc_unheaded: Dict[Tuple[int, int, int, int, int], Any] = {}
    for nr in cand_rows:
        sv = _eff_ver(nr)
        sec = _eff_sec(nr)
        if sec:
            by_section.setdefault((nr.index_run_id, nr.source_id, sv, sec), []).append(nr)
        else:
            by_doc_unheaded[(nr.index_run_id, nr.source_id, sv, nr.document_id, nr.chunk_index)] = nr

    for c, row in prose_items:
        sv = _eff_ver(row)
        sec = _eff_sec(row)
        added_ids: List[int] = []
        blocks: List[Dict[str, Any]] = []

        if sec:
            siblings = [
                s for s in by_section.get((row.index_run_id, row.source_id, sv, sec), [])
                if s.id != row.id and s.id not in primary_ids
            ]
            # Pick nearest before and after within SAME section (small-to-big parent expansion)
            befores = [s for s in siblings if s.chunk_index < row.chunk_index]
            afters = [s for s in siblings if s.chunk_index > row.chunk_index]
            chosen_before = befores[-1:] if befores else []
            chosen_after = afters[:1] if afters else []
            extra_slots = max_siblings - (len(chosen_before) + len(chosen_after))
            if extra_slots > 0:
                rem_after = afters[1:1 + extra_slots]
                chosen_after.extend(rem_after)
                extra_slots -= len(rem_after)
            if extra_slots > 0 and len(befores) > 1:
                chosen_before = befores[-1 - extra_slots:-1] + chosen_before

            if chosen_before:
                prev_joined = "\n".join(_trim_neighbor_text(b.content, char_cap, from_end=True) for b in chosen_before if b.content)
                if prev_joined:
                    c["prev_context"] = prev_joined
                    blocks.append({
                        "position": "before",
                        "section_id": sec,
                        "chunk_id": chosen_before[-1].id,
                        "text": f"[Context before]: {prev_joined}",
                    })
                    for b in chosen_before:
                        added_ids.append(b.id)
            if chosen_after:
                next_joined = "\n".join(_trim_neighbor_text(a.content, char_cap, from_end=False) for a in chosen_after if a.content)
                if next_joined:
                    c["next_context"] = next_joined
                    blocks.append({
                        "position": "after",
                        "section_id": sec,
                        "chunk_id": chosen_after[0].id,
                        "text": f"[Context after]: {next_joined}",
                    })
                    for a in chosen_after:
                        added_ids.append(a.id)
        else:
            # Unheaded prose fallback: strictly same (index_run_id, source_id, source_version, document_id) and BOTH section_id empty
            prev_r = by_doc_unheaded.get((row.index_run_id, row.source_id, sv, row.document_id, row.chunk_index - 1))
            next_r = by_doc_unheaded.get((row.index_run_id, row.source_id, sv, row.document_id, row.chunk_index + 1))
            if prev_r and prev_r.id not in primary_ids and prev_r.content:
                txt = _trim_neighbor_text(prev_r.content, char_cap, from_end=True)
                c["prev_context"] = txt
                blocks.append({"position": "before", "chunk_id": prev_r.id, "text": f"[Context before]: {txt}"})
                added_ids.append(prev_r.id)
            if next_r and next_r.id not in primary_ids and next_r.content:
                txt = _trim_neighbor_text(next_r.content, char_cap, from_end=False)
                c["next_context"] = txt
                blocks.append({"position": "after", "chunk_id": next_r.id, "text": f"[Context after]: {txt}"})
                added_ids.append(next_r.id)

        if added_ids:
            c["enrichment_chunk_ids"] = added_ids
        if blocks:
            c["context_only_blocks"] = blocks


def promote_same_section_prose_continuations(
    db: Optional[Session],
    prompt_chunks: List[Dict[str, Any]],
    *,
    ctx_cfg: Optional[ContextConfig] = None,
    max_anchors: int = 4,
    max_before: int = 1,
    max_after: int = 4,
    max_total_chunks: int = 24,
) -> Tuple[List[Dict[str, Any]], List[int]]:
    """
    After the evidence gate passes, promote contiguous same-section non-row prose
    continuations (e.g., list items/committee members/projects spanning adjacent chunks)
    into primary citable `prompt_chunks` within `context_token_budget`.

    Strictly excludes:
    - row-serialized / DB record chunks (`is_row_chunk` / `record_id is not None`)
    - cross-section, cross-document, cross-version, or quarantined chunks.
    """
    if db is None or not prompt_chunks:
        return prompt_chunks, []

    cfg = ctx_cfg or resolve_context_config()
    budget = int(cfg.context_token_budget)
    current_tokens = sum(count_embedder_tokens(c.get("content") or "") for c in prompt_chunks)
    if current_tokens >= budget or len(prompt_chunks) >= max_total_chunks:
        return prompt_chunks, []

    from db import Chunk

    existing_ids: Set[int] = {
        int(c["chunk_id"]) for c in prompt_chunks if c.get("chunk_id") is not None
    }
    if not existing_ids:
        return prompt_chunks, []

    anchor_rows = {
        r.id: r
        for r in db.query(Chunk).filter(Chunk.id.in_(list(existing_ids))).all()
    }

    # Select top-ranked non-row prose anchors (prioritize explicit lexical matches first)
    ordered_chunks = sorted(
        prompt_chunks,
        key=lambda c: (
            -(float((c.get("signals") or {}).get("lexical_score") or 0.0)),
            c.get("rank", 9999),
            -(float(c.get("score") or 0.0)),
        ),
    )
    selected_anchors: List[Tuple[Dict[str, Any], Any]] = []
    seen_sections: Set[Tuple[Any, Any, Any, Any]] = set()
    for c in ordered_chunks:
        if is_row_chunk(c):
            continue
        cid = c.get("chunk_id")
        row = anchor_rows.get(cid)
        if row is None or is_row_chunk(row) or row.document_id is None:
            continue
        sv = int(getattr(row, "source_version", None) or 1)
        sec = getattr(row, "section_id", None) or (
            (row.metadata_ or {}).get("section_id") if isinstance(row.metadata_, dict) else None
        )
        key = (row.index_run_id, row.source_id, row.document_id, sv, sec)
        if key in seen_sections:
            continue
        seen_sections.add(key)
        selected_anchors.append((c, row))
        if len(selected_anchors) >= max_anchors:
            break

    if not selected_anchors:
        return prompt_chunks, []

    promoted: List[Dict[str, Any]] = []
    promoted_ids: List[int] = []
    next_rank = max((int(c.get("rank") or 0) for c in prompt_chunks), default=0) + 1

    for anchor_dict, anchor_row in selected_anchors:
        if current_tokens >= budget or (len(prompt_chunks) + len(promoted)) >= max_total_chunks:
            break
        sv = int(getattr(anchor_row, "source_version", None) or 1)
        sec = getattr(anchor_row, "section_id", None) or (
            (anchor_row.metadata_ or {}).get("section_id")
            if isinstance(anchor_row.metadata_, dict)
            else None
        )
        lo_idx = max(0, int(anchor_row.chunk_index) - max_before)
        hi_idx = int(anchor_row.chunk_index) + max_after

        q = db.query(Chunk).filter(
            Chunk.index_run_id == anchor_row.index_run_id,
            Chunk.source_id == anchor_row.source_id,
            Chunk.document_id == anchor_row.document_id,
            Chunk.record_id.is_(None),
            Chunk.chunk_index >= lo_idx,
            Chunk.chunk_index <= hi_idx,
        )
        cand_rows = sorted(q.all(), key=lambda r: (abs(r.chunk_index - anchor_row.chunk_index), r.chunk_index))
        anchor_meta = anchor_dict.get("metadata") if isinstance(anchor_dict.get("metadata"), dict) else {}

        for sib in cand_rows:
            if sib.id in existing_ids:
                continue
            sib_sv = int(getattr(sib, "source_version", None) or 1)
            if sib_sv != sv:
                continue
            sib_sec = getattr(sib, "section_id", None) or (
                (sib.metadata_ or {}).get("section_id") if isinstance(sib.metadata_, dict) else None
            )
            if sib_sec != sec:
                continue
            if is_row_chunk(sib) or is_chunk_quarantined(sib):
                continue
            content = (sib.content or "").strip()
            if not content:
                continue
            sib_toks = count_embedder_tokens(content)
            if (current_tokens + sib_toks) > budget or (len(prompt_chunks) + len(promoted)) >= max_total_chunks:
                continue

            sib_meta = dict(sib.metadata_) if isinstance(sib.metadata_, dict) else {}
            if "source_name" not in sib_meta and anchor_meta.get("source_name"):
                sib_meta["source_name"] = anchor_meta["source_name"]
            promoted.append({
                "chunk_id": sib.id,
                "source_id": sib.source_id,
                "document_id": sib.document_id,
                "record_id": None,
                "index_run_id": sib.index_run_id,
                "chunk_index": sib.chunk_index,
                "source_version": sib_sv,
                "section_id": sib_sec,
                "heading_path": getattr(sib, "heading_path", None),
                "origin": getattr(sib, "origin", None) or sib_meta.get("origin") or "native_text",
                "origin_confidence": getattr(sib, "origin_confidence", None),
                "chunker_version": getattr(sib, "chunker_version", None),
                "content": sib.content,
                "metadata": sib_meta,
                "score": round(max(0.01, float(anchor_dict.get("score") or 0.1) * 0.9), 6),
                "rank": next_rank,
                "used_in_prompt": True,
                "signals": {"promoted_section_continuation": True},
            })
            existing_ids.add(sib.id)
            promoted_ids.append(sib.id)
            current_tokens += sib_toks
            next_rank += 1

    if not promoted:
        return prompt_chunks, []

    promoted_set = set(promoted_ids)
    for c in prompt_chunks:
        enr = list(c.get("enrichment_chunk_ids") or [])
        if any(eid in promoted_set for eid in enr):
            c.pop("prev_context", None)
            c.pop("next_context", None)
            c.pop("context_only_blocks", None)
            c["enrichment_chunk_ids"] = [eid for eid in enr if eid not in promoted_set]

    return prompt_chunks + promoted, promoted_ids
