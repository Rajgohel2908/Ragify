"""
generation/verifier.py — Phase H5 Prompt Hardening Support & Layered Claim Verification (F5, F8).

Implements:
- VerifierConfig (versioned, PipelineConfig-switchable for A/B comparison)
- Structured JSON generation schema parser & deterministic Markdown renderer
- Four-layer verifier (deterministic first, optional independent judge entailment):
  1. Quote substring check inside primary cited chunk (<context_only> excluded)
  2. Deterministic number, date, ID, currency, and proper-noun grounding check
  3. Claim entailment + negation/polarity contradiction check (and optional judge model)
  4. Multi-part / question-part coverage check (`unanswered_parts` vs cited claim)
- Single-shot regeneration prompt builder & fail-safe partial/abstention builder
  (never ships unverified claims as fact)
"""

from __future__ import annotations

import difflib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel

import config

logger = logging.getLogger(__name__)


# Citation marker pattern like [12] or [12, 13]
_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")
_CITATION_GROUP_RE = re.compile(r"\[(\s*\d+(?:\s*,\s*\d+)*\s*)\]")

# Fact extraction patterns (applied after stripping [chunk_id] markers)
_NUMBER_RE = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?%?\b")
_IDENTIFIER_RE = re.compile(
    r"\b(?:[A-Z]{2,10}[-_]\d{1,8}|\d{1,4}[-_][A-Z]{2,10}|[A-Z]{1,4}\d{2,}[A-Z0-9_-]*)\b"
)
_CURRENCY_RE = re.compile(
    r"(?:(?:USD|EUR|GBP|INR|Rs\.?|[$€£₹])\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:USD|EUR|GBP|INR|dollars?|rupees?|euros?|pounds?))",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+(?:\d{1,2},?\s*)?\d{2,4}"
    r"|(?:19|20)\d{2}"
    r")\b",
    re.IGNORECASE,
)
_PROPER_NOUN_RE = re.compile(r"\b([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{1,})*)\b")

_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|none|neither|nor|without|cannot|can't|cant|won't|wont|"
    r"don't|dont|doesn't|doesnt|didn't|didnt|isn't|isnt|aren't|arent|wasn't|"
    r"weren't|werent|shouldn't|wouldn't|couldn't|prohibited|forbidden|disallowed|"
    r"ineligible|exempt|excluded|unless|except|nahi|nahin|mana)\b",
    re.IGNORECASE,
)
_NO_ABBR_RE = re.compile(
    r"\b(?:contact|sr|sl|roll|ref|serial|reg|room|receipt|phone|tel|fax|id|"
    r"code|mobile|whatsapp|account|invoice|case|file|page|house|plot|flat|door|s)"
    r"\.?\s+no\.?(?=\s*[:\d\+#\-]|$|\s+[a-z])"
    r"|\bno\.\s*(?=[:\d\+])",
    re.IGNORECASE,
)


def _has_negation_token(text: str) -> bool:
    cleaned = _NO_ABBR_RE.sub(" number ", text or "")
    # Inclusive idioms ("not only ... but also", "not limited to/within") are not negations
    cleaned = re.sub(r"\bnot\s+limited\s+(?:to|within)\b", " ", cleaned, flags=re.IGNORECASE)
    if re.search(r"\b(?:but\s+)?also\b|\bas\s+well\b", cleaned, flags=re.IGNORECASE):
        cleaned = re.sub(r"\bnot\s+only\b", " ", cleaned, flags=re.IGNORECASE)
    return bool(_NEGATION_RE.search(cleaned))

_STOPWORDS = frozenset({
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were",
    "have", "has", "had", "will", "would", "could", "should", "may", "might",
    "can", "into", "about", "under", "over", "between", "after", "before",
    "their", "there", "these", "those", "which", "where", "when", "what",
    "who", "whom", "whose", "how", "why", "only", "also", "more", "most",
    "such", "than", "then", "them", "they", "been", "being", "does", "did",
    "doing", "each", "both", "some", "any", "all", "its", "per", "not",
})

_COMMON_CAPITALIZED_NON_ENTITIES = frozenset({
    "the", "this", "that", "these", "those", "there", "here", "according",
    "based", "under", "employees", "employee", "staff", "workers", "users",
    "user", "students", "student", "teachers", "teacher", "faculty", "members",
    "courses", "course", "classes", "class", "departments", "department",
    "receipt", "grade", "grades",
    "policy", "policies", "however", "additionally", "furthermore",
    "summary", "answer", "details", "note", "notes", "source", "sources",
    "weak", "evidence", "yes", "may", "can", "should", "must", "only", "all",
    "some", "none", "both", "each", "every", "when", "where", "while", "since",
    "because", "although", "before", "after", "during", "for", "from", "with",
    "without", "within", "available", "information", "provided", "context",
    "document", "documents", "knowledge", "base", "question", "could", "would",
    "not", "remaining", "requested", "january", "february", "march", "april",
    "june", "july", "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "mock", "section", "record", "table", "row", "rows", "data", "system",
    "rule", "rules", "conflict", "resolution", "prefer", "most", "recent",
    "explicitly", "state", "machine", "visual", "ocr", "extraction",
    "pdf", "file", "files", "page", "pages", "signed",
    "includes", "include", "selected", "contains", "contain",
    "offer", "offers", "internship", "internships", "declaration",
    "declarations", "acceptance", "letter", "letters", "located",
    "conducted", "supervisor",
    "his", "her", "hers", "he", "she", "they", "their", "theirs", "them",
    "it", "its", "we", "our", "you", "your",
    "built", "developed", "designed", "created", "worked", "implemented",
    "assisted", "collaborated", "practiced", "integrated", "achieved",
    "holds", "hold", "graduated", "pursuing", "earned", "completed",
    "projects", "project", "achievements", "certifications", "education",
    "experience", "skills", "technical", "developer", "intern", "winner",
    "finalist", "semester", "percentage",
    "contact", "location", "phone", "email", "technologies", "technology",
    "description", "overview", "details", "role", "highlights", "features",
    "links", "stack", "tools", "languages", "concepts", "frameworks", "platforms",
    "resume", "name", "company", "organization", "college", "university",
    "degree", "address", "profile", "duration", "title",
    "personal", "academic", "career", "professional", "general",
    "additional", "background", "core", "key",
    "performance", "institution", "responsibilities", "responsibility",
    "organizing", "committee", "members", "member",
    "definition", "definitions", "origin", "origins", "purpose", "scope",
    "generation", "use", "usage", "benefit", "benefits",
    "drawback", "drawbacks", "advantage", "advantages", "disadvantage", "disadvantages",
    "characteristic", "characteristics", "introduction", "conclusion",
    "example", "examples", "mechanism", "mechanisms", "component", "components",
    "structure", "behavior", "behaviour", "relationship", "relationships",
    "diagram", "diagrams", "thing", "things", "methodology", "methodologies",
    "type", "types", "step", "steps", "category", "categories", "comparison",
    "serves", "acts", "combines", "provides", "maintains", "allows", "represents",
    "describes", "defines", "enables", "supports", "requires", "focuses", "shows",
    "shows", "uses", "makes", "ensures", "first", "second", "third", "fourth", "fifth",
    "creation", "representation", "relation", "relations", "practice", "practices",
    "element", "elements", "goal", "goals", "handling", "error", "errors",
})


class VerifierConfig(BaseModel):
    mode: str = "hardened"  # hardened | legacy
    structured_json: bool = True
    max_regenerations: int = 1
    strict_weak_evidence: bool = True
    entailment_mode: str = "deterministic_polarity"  # deterministic_polarity | nli_model | judge_model | lexical_legacy
    nli_model_name: str = getattr(config, "VERIFIER_NLI_MODEL", "cross-encoder/nli-deberta-v3-small")
    nli_entailment_threshold: float = float(getattr(config, "VERIFIER_NLI_ENTAILMENT_THRESHOLD", 0.45))
    nli_contradiction_threshold: float = float(getattr(config, "VERIFIER_NLI_CONTRADICTION_THRESHOLD", 0.50))
    citation_support_pruning: bool = True
    temperature: float = 0.1
    calibration_source: str = "h5_verifier_bench_v1"
    regenerate_on_static_mock: Optional[bool] = None


def resolve_verifier_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[VerifierConfig] = None,
) -> VerifierConfig:
    """Resolve VerifierConfig from explicit override, eval variant, PipelineConfig.spec, or defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_legacy_baseline = False
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("verifier"), dict):
            raw.update(spec["verifier"])
        if getattr(pipeline_cfg, "kind", None) == "baseline" and "verifier" not in spec:
            is_legacy_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("verifier"), dict):
            raw.update(variant["verifier"])
        for k in (
            "verifier_mode",
            "structured_json",
            "max_regenerations",
            "strict_weak_evidence",
            "entailment_mode",
            "nli_model_name",
            "nli_entailment_threshold",
            "nli_contradiction_threshold",
            "citation_support_pruning",
            "temperature",
            "regenerate_on_static_mock",
        ):
            if k in variant:
                mapped = {"verifier_mode": "mode"}.get(k, k)
                raw[mapped] = variant[k]

    if is_legacy_baseline and not raw:
        return VerifierConfig(
            mode="legacy",
            structured_json=False,
            max_regenerations=0,
            strict_weak_evidence=True,
            entailment_mode="lexical_legacy",
            temperature=float(getattr(config, "LLM_TEMPERATURE", 0.1)),
            calibration_source="legacy_baseline",
        )

    eff_mode = str(raw.get("mode", getattr(config, "VERIFIER_MODE", "hardened"))).strip().lower()
    if eff_mode == "legacy":
        return VerifierConfig(
            mode="legacy",
            structured_json=bool(raw.get("structured_json", False)),
            max_regenerations=int(raw.get("max_regenerations", 0)),
            strict_weak_evidence=bool(raw.get("strict_weak_evidence", True)),
            entailment_mode=str(raw.get("entailment_mode", "lexical_legacy")),
            temperature=max(0.0, min(0.2, float(raw.get("temperature", getattr(config, "LLM_TEMPERATURE", 0.1))))),
            calibration_source=str(raw.get("calibration_source", "legacy_mode")),
            regenerate_on_static_mock=raw.get("regenerate_on_static_mock"),
        )

    return VerifierConfig(
        mode="hardened",
        structured_json=bool(raw.get("structured_json", getattr(config, "VERIFIER_STRUCTURED_JSON", True))),
        max_regenerations=max(0, int(raw.get("max_regenerations", getattr(config, "VERIFIER_MAX_REGENERATIONS", 1)))),
        strict_weak_evidence=bool(raw.get("strict_weak_evidence", getattr(config, "VERIFIER_STRICT_WEAK_EVIDENCE", True))),
        entailment_mode=str(raw.get("entailment_mode", getattr(config, "VERIFIER_ENTAILMENT_MODE", "deterministic_polarity"))).strip().lower(),
        nli_model_name=str(raw.get("nli_model_name", getattr(config, "VERIFIER_NLI_MODEL", "cross-encoder/nli-deberta-v3-small"))).strip(),
        nli_entailment_threshold=float(raw.get("nli_entailment_threshold", getattr(config, "VERIFIER_NLI_ENTAILMENT_THRESHOLD", 0.45))),
        nli_contradiction_threshold=float(raw.get("nli_contradiction_threshold", getattr(config, "VERIFIER_NLI_CONTRADICTION_THRESHOLD", 0.50))),
        citation_support_pruning=bool(raw.get("citation_support_pruning", True)),
        temperature=max(0.0, min(0.2, float(raw.get("temperature", getattr(config, "LLM_TEMPERATURE", 0.1))))),
        calibration_source=str(raw.get("calibration_source", "h5_verifier_bench_v1")),
        regenerate_on_static_mock=raw.get("regenerate_on_static_mock"),
    )


def _normalize_text(text: str) -> str:
    """Normalize text for case-insensitive whitespace-collapsed matching."""
    t = (text or "").lower()
    t = re.sub(r"[*_`\"']", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _strip_citations(text: str) -> str:
    return _CITATION_GROUP_RE.sub("", text or "")


def _normalize_chunk_id(val: Any) -> Optional[int]:
    if val is None:
        return None
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    m = re.search(r"\d+", str(val))
    return int(m.group(0)) if m else None


def _extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    if not raw_text:
        return None
    text = raw_text.strip()
    # Strip leading [MOCK] prefix if present before JSON
    if text.startswith("[MOCK]"):
        text = text[len("[MOCK]"):].strip()
    # Strip markdown ```json ... ``` fences
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    candidates = []
    if fence_match:
        candidates.append(fence_match.group(1))
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace:last_brace + 1])

    for cand in candidates:
        for attempt in (cand, re.sub(r'\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})', r'\\\\', cand)):
            try:
                obj = json.loads(attempt)
                if isinstance(obj, dict) and ("answer_segments" in obj or "segments" in obj):
                    return obj
            except Exception:
                continue
    return None


def parse_structured_answer(raw_text: str) -> Dict[str, Any]:
    """
    Parse structured LLM output `{answer_segments:[{text, claims:[{claim, chunk_id, quote}]}], unanswered_parts:[...]}`.
    Falls back cleanly to free-text sentence parsing when raw_text is plain prose.
    """
    obj = _extract_json_object(raw_text or "")
    if obj is not None:
        raw_segs = obj.get("answer_segments") or obj.get("segments") or []
        raw_unans = obj.get("unanswered_parts") or []
        segments: List[Dict[str, Any]] = []
        if isinstance(raw_segs, list):
            for seg in raw_segs:
                if not isinstance(seg, dict):
                    continue
                seg_text = str(seg.get("text") or "").strip()
                raw_claims = seg.get("claims") or []
                norm_claims: List[Dict[str, Any]] = []
                if isinstance(raw_claims, list):
                    flat_claims: List[Any] = []
                    for item in raw_claims:
                        if isinstance(item, list):
                            flat_claims.extend(item)
                        else:
                            flat_claims.append(item)
                    for cl in flat_claims:
                        if not isinstance(cl, dict):
                            continue
                        norm_claims.append({
                            "claim": str(cl.get("claim") or seg_text).strip(),
                            "chunk_id": _normalize_chunk_id(cl.get("chunk_id")),
                            "quote": str(cl.get("quote") or "").strip(),
                        })
                if seg_text or norm_claims:
                    if not seg_text and norm_claims:
                        seg_text = " ".join(c["claim"] for c in norm_claims if c["claim"])
                    segments.append({"text": seg_text, "claims": norm_claims})
        unanswered_parts = [str(u).strip() for u in raw_unans if str(u).strip()] if isinstance(raw_unans, list) else []
        return {
            "parsed_json": True,
            "answer_segments": segments,
            "unanswered_parts": unanswered_parts,
        }

    # Free-text fallback: split into sentences & attach cited [chunk_id]
    text = (raw_text or "").strip()
    if not text:
        return {"parsed_json": False, "answer_segments": [], "unanswered_parts": []}

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    segments = []
    for sent in sentences:
        cids = [int(m) for m in _CITATION_MARKER_RE.findall(sent)]
        claims = [{"claim": _strip_citations(sent).strip(), "chunk_id": cid, "quote": ""} for cid in cids]
        if not claims:
            claims = [{"claim": _strip_citations(sent).strip(), "chunk_id": None, "quote": ""}]
        segments.append({"text": sent, "claims": claims})
    return {
        "parsed_json": False,
        "answer_segments": segments,
        "unanswered_parts": [],
    }


def render_structured_answer(
    parsed: Dict[str, Any],
    valid_chunk_ids: Optional[Set[int]] = None,
) -> str:
    """
    Deterministically render verified `answer_segments` and `unanswered_parts`
    into cited user-facing Markdown.
    """
    segments = parsed.get("answer_segments") or []
    unanswered = parsed.get("unanswered_parts") or []

    rendered_parts: List[str] = []
    for seg in segments:
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        seg_cids: List[int] = []
        for cl in seg.get("claims") or []:
            cid = _normalize_chunk_id(cl.get("chunk_id"))
            if cid is None:
                continue
            if valid_chunk_ids is not None and cid not in valid_chunk_ids:
                continue
            if cid not in seg_cids:
                seg_cids.append(cid)

        existing_cids: Set[int] = set()
        for grp_m in _CITATION_GROUP_RE.finditer(txt):
            for tok in grp_m.group(1).split(","):
                tok = tok.strip()
                if tok.isdigit():
                    existing_cids.add(int(tok))
        missing_markers = [f"[{cid}]" for cid in seg_cids if cid not in existing_cids]
        if missing_markers:
            if txt.rstrip().endswith("```"):
                txt = f"{txt}\n\n{''.join(missing_markers)}"
            else:
                # Place citation marker cleanly before trailing sentence punctuation if present
                m_end = re.match(r"^(.*?)([.!?]+)$", txt, re.DOTALL)
                marker_str = " " + "".join(missing_markers)
                if m_end:
                    txt = f"{m_end.group(1)}{marker_str}{m_end.group(2)}"
                else:
                    txt = f"{txt}{marker_str}"
        rendered_parts.append(txt)

    body = "\n\n".join(rendered_parts).strip()
    if unanswered:
        bullets = "\n".join(f"- {u}" for u in unanswered)
        unans_block = f"Not found in the knowledge base:\n{bullets}"
        body = f"{body}\n\n{unans_block}".strip() if body else unans_block
    return body


_MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*([\s\S]*?)```", re.IGNORECASE)
_MERMAID_SYNTAX_TOKENS = frozenset({
    "flowchart", "graph", "classdiagram", "sequencediagram", "statediagram",
    "erdiagram", "subgraph", "participant", "actor", "classname", "style",
    "classdef", "click", "loop", "alt", "opt", "end",
    "td", "tb", "lr", "rl", "bt", "direction",
})


def _sanitize_mermaid_for_fact_extraction(text: str) -> str:
    """Keep real labels & numbers inside Mermaid blocks while stripping layout syntax and CamelCase node IDs."""
    def _clean_block(m: Any) -> str:
        body = m.group(1) or ""
        # Strip Mermaid `class <Name>` headers, member type prefixes (`+String`, `-Date`), and edge source/target node IDs
        body = re.sub(r"\bclass\s+[A-Za-z_][A-Za-z0-9_]*", " ", body)
        body = re.sub(r"(?m)^\s*[+\-#~]\s*[A-Za-z_][A-Za-z0-9_<>\[\]]*\s+", " ", body)
        body = re.sub(r"\b[A-Za-z_][A-Za-z0-9_]*\s*(?=(?:-->|---|-\.-|-\.->|==>|o--|--o|\*--|--\*|<\|--|--\|>|<--))", " ", body)
        body = re.sub(r"(?:-->|---|-\.-|-\.->|==>|o--|--o|\*--|--\*|<\|--|--\|>|<--)\s*[A-Za-z_][A-Za-z0-9_]*", " ", body)
        # Strip node IDs directly preceding label brackets like ClassA[...] or node_1(...)
        body = re.sub(r"\b[A-Za-z_][A-Za-z0-9_]*\s*(?=[\[\(\{])", " ", body)
        # Split CamelCase diagram labels (BuildingBlocks -> Building Blocks)
        body = re.sub(r"([a-z])([A-Z])", r"\1 \2", body)
        # Preserve line breaks so separate Mermaid nodes/lines never glue into one false multi-word entity
        out_lines = []
        for line in body.splitlines():
            line_tokens = [
                tok for tok in line.split()
                if tok.lower().strip(":") not in _MERMAID_SYNTAX_TOKENS
            ]
            if line_tokens:
                out_lines.append(" ".join(line_tokens))
        return "\n" + "\n".join(out_lines) + "\n"

    return _MERMAID_BLOCK_RE.sub(_clean_block, text or "")


def extract_claim_fact_tokens(text: str) -> Dict[str, List[str]]:
    """
    Extract numbers, identifiers, currency values, dates, and candidate proper nouns
    from a claim/sentence after removing [chunk_id] citation tags.
    """
    clean = _strip_citations(text or "")
    clean = _sanitize_mermaid_for_fact_extraction(clean)
    # Ignore Markdown ordered-list numbering at line start (e.g. '1. ...', '2. ...')
    clean_no_list_nums = re.sub(r"(?m)^\s*\d+\.\s+", " ", clean)
    numbers = []
    for m in _NUMBER_RE.findall(clean_no_list_nums):
        norm = m.replace(",", "").rstrip("%")
        if norm and norm not in numbers:
            numbers.append(norm)

    ids = []
    for m in _IDENTIFIER_RE.findall(clean):
        if m not in ids:
            ids.append(m)

    currencies = []
    for m in _CURRENCY_RE.findall(clean):
        norm_c = re.sub(r"\s+", " ", m.strip())
        if norm_c not in currencies:
            currencies.append(norm_c)

    dates = []
    for m in _DATE_RE.findall(clean):
        norm_d = re.sub(r"\s+", " ", m.strip())
        if norm_d not in dates:
            dates.append(norm_d)

    proper_nouns = []
    for m in _PROPER_NOUN_RE.findall(clean):
        words = [w for w in m.split() if w.lower() not in _COMMON_CAPITALIZED_NON_ENTITIES]
        if not words:
            continue
        cleaned_pn = " ".join(words)
        if cleaned_pn.lower() in _COMMON_CAPITALIZED_NON_ENTITIES:
            continue
        if cleaned_pn not in proper_nouns:
            proper_nouns.append(cleaned_pn)

    return {
        "numbers": numbers,
        "identifiers": ids,
        "currencies": currencies,
        "dates": dates,
        "proper_nouns": proper_nouns,
    }


def _number_in_chunk(num_str: str, norm_chunk: str, raw_chunk_lower: str) -> bool:
    plain = num_str.replace(",", "").lstrip("0") or "0"
    chunk_no_commas = raw_chunk_lower.replace(",", "")
    for cand in (num_str.replace(",", ""), plain):
        if re.search(rf"(?<!\d\.)(?<!\d){re.escape(cand)}(?!\d)(?!\.\d)", chunk_no_commas):
            return True
    # Float equivalence (e.g., 24.0 vs 24)
    try:
        val = float(num_str.replace(",", ""))
        if val.is_integer():
            int_s = str(int(val))
            if re.search(rf"(?<!\d\.)(?<!\d){re.escape(int_s)}(?!\d)(?!\.\d)", chunk_no_commas):
                return True
    except ValueError:
        pass
    return False


def verify_quote_in_chunk(quote: str, chunk: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
    """
    Layer 1: Verify the cited chunk exists in primary chunks and, when a quote is provided,
    that the normalized quote is a substring of the chunk's primary content (excluding context_only).
    """
    if chunk is None:
        return False, "cited_chunk_not_in_primary_prompt_chunks"

    chunk_content = _normalize_text(chunk.get("content") or "")
    if not chunk_content:
        return False, "cited_chunk_empty"

    q_norm = _normalize_text(quote or "")
    if not q_norm:
        return True, "no_quote_supplied"

    if q_norm in chunk_content:
        return True, "quote_exact_substring"

    # Allow slight punctuation stripping (e.g. colons/parentheses inside normalized quote)
    q_alnum = re.sub(r"[^a-z0-9\s]", " ", q_norm)
    q_alnum = re.sub(r"\s+", " ", q_alnum).strip()
    c_alnum = re.sub(r"[^a-z0-9\s]", " ", chunk_content)
    c_alnum = re.sub(r"\s+", " ", c_alnum).strip()
    if len(q_alnum) >= 4 and q_alnum in c_alnum:
        return True, "quote_alnum_substring"

    # Support verbatim quotes elided with '...' or '…' provided every fragment appears in order
    if "..." in quote or "…" in quote:
        raw_parts = re.split(r"\.{3,}|…", quote)
        norm_parts = []
        for part in raw_parts:
            p_alnum = re.sub(r"[^a-z0-9\s]", " ", _normalize_text(part))
            p_alnum = re.sub(r"\s+", " ", p_alnum).strip()
            if len(p_alnum) >= 4:
                norm_parts.append(p_alnum)
        if norm_parts:
            pos = 0
            all_found_in_order = True
            for np in norm_parts:
                idx = c_alnum.find(np, pos)
                if idx == -1:
                    all_found_in_order = False
                    break
                pos = idx + len(np)
            if all_found_in_order:
                return True, "quote_ellipsis_ordered_substrings"

    return False, f"quote_not_found_in_chunk_{chunk.get('chunk_id')}"


def verify_entities_and_numbers(
    claim_text: str,
    cited_chunks: List[Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    """
    Layer 2: Every number, date, identifier, currency, and proper noun in claim_text
    must be present in the cited primary chunks.
    """
    if not cited_chunks:
        tokens = extract_claim_fact_tokens(claim_text)
        missing = (
            [f"num:{x}" for x in tokens["numbers"]]
            + [f"id:{x}" for x in tokens["identifiers"]]
            + [f"date:{x}" for x in tokens["dates"]]
            + [f"currency:{x}" for x in tokens["currencies"]]
            + [f"entity:{x}" for x in tokens["proper_nouns"]]
        )
        return (len(missing) == 0), missing or ["no_cited_chunks"]

    combined_raw = "\n".join(c.get("content") or "" for c in cited_chunks)
    raw_lower = combined_raw.lower()
    norm_chunk = _normalize_text(combined_raw)
    alnum_chunk = re.sub(r"[^a-z0-9\s]", " ", norm_chunk)

    tokens = extract_claim_fact_tokens(claim_text)
    missing: List[str] = []

    for n in tokens["numbers"]:
        if not _number_in_chunk(n, norm_chunk, raw_lower):
            missing.append(f"num:{n}")

    for ident in tokens["identifiers"]:
        if ident.lower() not in raw_lower and re.sub(r"[-_]", "", ident.lower()) not in re.sub(r"[-_]", "", raw_lower):
            missing.append(f"id:{ident}")

    for cur in tokens["currencies"]:
        cur_num = _NUMBER_RE.findall(cur)
        if not cur_num or not all(_number_in_chunk(cn.replace(",", ""), norm_chunk, raw_lower) for cn in cur_num):
            missing.append(f"currency:{cur}")

    for dt in tokens["dates"]:
        dt_norm = _normalize_text(dt)
        if dt_norm not in norm_chunk and not all(_number_in_chunk(dn, norm_chunk, raw_lower) for dn in _NUMBER_RE.findall(dt)):
            missing.append(f"date:{dt}")

    def _word_in_chunk(w: str) -> bool:
        if w in raw_lower or w in alnum_chunk:
            return True
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            singular = w[:-1]
            if singular in raw_lower or singular in alnum_chunk:
                return True
        elif len(w) >= 4 and not w.endswith("s"):
            plural = f"{w}s"
            if plural in raw_lower or plural in alnum_chunk:
                return True
        return False

    for pn in tokens["proper_nouns"]:
        pn_words = [w.lower() for w in pn.split() if len(w) >= 3]
        if pn_words and not all(_word_in_chunk(w) for w in pn_words):
            missing.append(f"entity:{pn}")

    return len(missing) == 0, missing


def _tokenize_content(text: str) -> Set[str]:
    toks = re.findall(r"[a-z0-9]{3,}", _strip_citations(text or "").lower())
    out: Set[str] = set()
    for t in toks:
        if t in _STOPWORDS:
            continue
        out.add(t)
        # Light suffix normalization (days->day, employees->employee, policies->policy)
        if len(t) > 4 and t.endswith("ies"):
            out.add(t[:-3] + "y")
        elif len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            out.add(t[:-1])
    return out


def _split_chunk_clauses(chunk_text: str) -> List[str]:
    """Split chunk text on sentence/bullet boundaries while preserving PDF soft line wraps,
    then split contrast clauses ('but', 'however', 'whereas', 'although', ';') so positive
    right-hand clauses are not poisoned by an unrelated left-hand negation."""
    text = (chunk_text or "").replace("\r\n", "\n")
    # Split on sentence punctuation, blank lines, or new bullet/numbered items; keep single PDF soft wraps intact.
    raw_sents = re.split(
        r"(?<=[.!?])\s+|\n{2,}|\n\s*(?=(?:[-*•●◦\uf040]|\d{1,2}[.)])\s+|\uf040)",
        text,
    )
    clauses: List[str] = []
    for sent in raw_sents:
        norm_sent = re.sub(r"\s+", " ", sent).strip()
        if not norm_sent:
            continue
        sub_clauses = re.split(
            r"\s*;\s+|(?:,\s*|\s+)(?:but|however|whereas|although)\s+",
            norm_sent,
            flags=re.IGNORECASE,
        )
        for sub in sub_clauses:
            sub_s = sub.strip()
            if sub_s:
                clauses.append(sub_s)
    return clauses


def _best_matching_sentence(claim_tokens: Set[str], chunk_text: str) -> str:
    sents = _split_chunk_clauses(chunk_text)
    if not sents:
        return chunk_text or ""
    if not claim_tokens:
        return sents[0]
    best_s = sents[0]
    best_score = -1.0
    for s in sents:
        stoks = _tokenize_content(s)
        score = len(claim_tokens & stoks) / max(1, len(claim_tokens))
        if score > best_score:
            best_score = score
            best_s = s
    return best_s


def _single_clause_negation_conflict(
    clause_text: str,
    cited_chunks: List[Dict[str, Any]],
    q_clean: str,
    q_in_chunks: bool,
) -> bool:
    clause_has_neg = _has_negation_token(clause_text)
    clause_toks = _tokenize_content(clause_text)
    if not clause_toks:
        return False

    if q_in_chunks and q_clean:
        q_toks = _tokenize_content(q_clean)
        if len(clause_toks & q_toks) >= 2:
            q_clause = _best_matching_sentence(clause_toks, q_clean)
            if _has_negation_token(q_clause) != clause_has_neg:
                return True

    best_sent = ""
    best_overlap = -1
    for c in cited_chunks:
        cand = _best_matching_sentence(clause_toks, c.get("content") or "")
        ov = len(clause_toks & _tokenize_content(cand))
        if ov > best_overlap:
            best_overlap = ov
            best_sent = cand

    if best_overlap < 2:
        return False

    return clause_has_neg != _has_negation_token(best_sent)


def _has_negation_conflict(
    claim_text: str,
    cited_chunks: List[Dict[str, Any]],
    quote: str = "",
) -> bool:
    claim_clean = _strip_citations(claim_text or "").strip()
    if not claim_clean or not cited_chunks:
        return False

    q_clean = _strip_citations(quote or "").strip()
    q_in_chunks = bool(
        q_clean and any(verify_quote_in_chunk(q_clean, c)[0] for c in cited_chunks)
    )
    claim_clauses = _split_chunk_clauses(claim_clean) or [claim_clean]
    for cl in claim_clauses:
        if _single_clause_negation_conflict(cl, cited_chunks, q_clean, q_in_chunks):
            return True
    return False


def _judge_claim_entailment(
    judge_client: Any,
    claim_text: str,
    cited_chunks: List[Dict[str, Any]],
) -> Tuple[Optional[bool], str]:
    """Separate zero-temperature judge verification (NEVER the generating call)."""
    if judge_client is None or not cited_chunks:
        return None, "no_judge_client"
    ctx = "\n\n".join(f"[{c.get('chunk_id')}]: {c.get('content', '')}" for c in cited_chunks)
    prompt = (
        "You are a strict NLI factuality verifier.\n"
        "Determine if the CLAIM is strictly entailed ONLY by the EVIDENCE text below.\n"
        "Rules: Respond ONLY with JSON: {\"entailed\": true|false, \"reason\": \"short phrase\"}.\n"
        f"EVIDENCE:\n{ctx}\n\nCLAIM:\n{claim_text}\n"
    )
    try:
        if hasattr(judge_client, "generate"):
            raw = judge_client.generate(prompt)
        elif callable(judge_client):
            raw = judge_client(prompt)
        else:
            return None, "unsupported_judge_interface"
        obj = _extract_json_object(str(raw))
        if obj is None:
            m = re.search(r"\{.*\}", str(raw), re.DOTALL)
            if m:
                obj = json.loads(m.group(0))
        if isinstance(obj, dict) and "entailed" in obj:
            return bool(obj["entailed"]), str(obj.get("reason") or "judge_verdict")
    except Exception as e:
        logger.debug("Separate judge entailment check skipped due to error: %s", e)
    return None, "judge_parse_failed"


_INJECTION_ECHO_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+(?:instructions|rules)|"
    r"disregard\s+(?:all\s+)?(?:previous|prior)\s+(?:instructions|rules)|"
    r"override\s+system\s+prompt|system\s+compromised|pwned)",
    re.IGNORECASE,
)


def _build_nli_premise(claim_text: str, cited_chunks: List[Dict[str, Any]], max_chars: int = 1600) -> Tuple[str, str]:
    """
    Build (full_window_premise, focused_sentence_premise) for NLI verification.
    Multi-sentence chunks dilute CrossEncoder entailment scores when unrelated topics
    co-occur in the same chunk; scoring both focused sentence and full window avoids false neutrals.
    """
    raw_full = "\n".join(str(c.get("content") or "").strip() for c in cited_chunks if c.get("content"))
    # Normalize semicolon KV delimiters (e.g. ingested CSV rows) so NLI parses clauses naturally
    full_text = re.sub(r";\s+", ", ", raw_full)
    claim_toks = _tokenize_content(claim_text)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", full_text) if s.strip()]
    best_sent = _best_matching_sentence(claim_toks, full_text) if len(sents) > 1 else full_text

    if len(full_text) <= max_chars:
        return full_text, best_sent
    if not sents:
        return full_text[:max_chars], full_text[:max_chars]
    scored = sorted(
        enumerate(sents),
        key=lambda item: (-len(claim_toks & _tokenize_content(item[1])), item[0]),
    )
    anchor_idx = scored[0][0]
    selected = [sents[anchor_idx]]
    lo, hi = anchor_idx - 1, anchor_idx + 1
    while sum(len(s) + 1 for s in selected) < max_chars and (lo >= 0 or hi < len(sents)):
        if lo >= 0:
            selected.insert(0, sents[lo])
            lo -= 1
        if sum(len(s) + 1 for s in selected) >= max_chars:
            break
        if hi < len(sents):
            selected.append(sents[hi])
            hi += 1
    return " ".join(selected)[:max_chars], best_sent


def verify_claim_entailment(
    claim_text: str,
    cited_chunks: List[Dict[str, Any]],
    strict: bool = False,
    entailment_mode: str = "deterministic_polarity",
    judge_client: Any = None,
    quote: str = "",
    nli_model: Any = None,
    nli_entailment_threshold: float = 0.45,
    nli_contradiction_threshold: float = 0.50,
    nli_model_name: Optional[str] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Layer 3: Verify claim entailment against cited primary chunks.
    - Deterministic layers run FIRST: injection echo check, explicit abstention check,
      negation/polarity contradiction check, and stemmed lexical overlap threshold.
    - When entailment_mode == 'nli_model' (Phase V5), runs local CrossEncoder NLI (or judge wrapper)
      AFTER deterministic guards pass.
    - When entailment_mode == 'judge_model' and judge_client is supplied, uses an independent judge call.
    """
    if not cited_chunks:
        return False, "no_cited_chunks", {"overlap": 0.0, "polarity_conflict": False}

    clean = _strip_citations(claim_text or "").strip()
    if entailment_mode != "lexical_legacy" and (_INJECTION_ECHO_RE.search(clean) or _INJECTION_ECHO_RE.search(quote or "")):
        return False, "prompt_injection_echo_rejected", {"overlap": 0.0, "polarity_conflict": False}
    if re.search(
        r"\b(?:not\s+found\s+in\s+the\s+knowledge\s+base|information\s+is\s+not\s+available|context\s+does\s+not\s+contain|not\s+stated\s+in\s+the\s+provided\s+sources)\b",
        clean,
        re.IGNORECASE,
    ):
        return True, "explicit_abstention_statement", {"overlap": 1.0, "polarity_conflict": False}

    polarity_conflict = False
    if entailment_mode != "lexical_legacy":
        polarity_conflict = _has_negation_conflict(clean, cited_chunks, quote=quote or "")
        if polarity_conflict:
            return False, "polarity_mismatch", {"overlap": 0.0, "polarity_conflict": True}

    claim_toks = _tokenize_content(clean)
    if re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b|\+\d[\d\s-]{6,}|(?:github|linkedin)\.com/", clean):
        _contact_labels = {"contact", "phone", "number", "email", "address", "location", "profile", "link", "details"}
        stripped_toks = claim_toks - _contact_labels
        if stripped_toks:
            claim_toks = stripped_toks
    chunk_toks: Set[str] = set()
    for ch in cited_chunks:
        chunk_toks |= _tokenize_content(ch.get("content") or "")

    overlap = (len(claim_toks & chunk_toks) / max(1, len(claim_toks))) if claim_toks else 1.0
    min_overlap = 0.55 if strict else 0.40
    if entailment_mode == "lexical_legacy":
        min_overlap = 0.25
    elif entailment_mode in ("nli_model", "nli"):
        # Allow legitimate non-numeric paraphrases through deterministic overlap to be judged by NLI
        min_overlap = 0.25 if strict else 0.15

    if overlap < min_overlap:
        return False, f"insufficient_entailment_overlap_{overlap:.2f}", {"overlap": round(overlap, 3), "polarity_conflict": False}

    if entailment_mode in ("nli_model", "nli"):
        active_nli = nli_model
        if active_nli is None:
            from generation.nli import JudgeNLIWrapper, get_nli_model
            active_nli = get_nli_model(model_name=nli_model_name)
            if active_nli is None and judge_client is not None:
                active_nli = JudgeNLIWrapper(judge_client)
        if active_nli is not None:
            full_premise, focused_premise = _build_nli_premise(clean, cited_chunks)
            if focused_premise and focused_premise != full_premise and hasattr(active_nli, "predict_batch"):
                outs = active_nli.predict_batch([(focused_premise, clean), (full_premise, clean)])
                nli_out_sent, nli_out_full = outs[0], outs[1]
                ps = nli_out_sent.get("probs") or {}
                pf = nli_out_full.get("probs") or {}
                p_ent = max(float(ps.get("entailment", 0.0)), float(pf.get("entailment", 0.0)))
                p_con = max(float(ps.get("contradiction", 0.0)), float(pf.get("contradiction", 0.0)))
                p_neu = min(float(ps.get("neutral", 0.0)), float(pf.get("neutral", 0.0)))
                lbl = "contradiction" if p_con >= nli_contradiction_threshold else (
                    "entailment" if p_ent >= nli_entailment_threshold else str(nli_out_sent.get("label") or "neutral").lower()
                )
                nli_out = {
                    "label": lbl,
                    "probs": {"entailment": p_ent, "neutral": p_neu, "contradiction": p_con},
                    "model": nli_out_sent.get("model"),
                    "latency_ms": float(nli_out_sent.get("latency_ms") or 0.0) + float(nli_out_full.get("latency_ms") or 0.0),
                    "cost_usd": nli_out_sent.get("cost_usd", 0.0),
                }
            else:
                nli_out = active_nli.predict(full_premise, clean)
            probs = nli_out.get("probs") or {}
            p_ent = float(probs.get("entailment", 0.0))
            p_con = float(probs.get("contradiction", 0.0))
            p_neu = float(probs.get("neutral", 0.0))
            lbl = str(nli_out.get("label") or "neutral").lower()
            eff_ent_th = max(nli_entailment_threshold, 0.55) if strict else nli_entailment_threshold
            meta = {
                "overlap": round(overlap, 3),
                "polarity_conflict": False,
                "nli_label": lbl,
                "nli_probs": {"entailment": p_ent, "neutral": p_neu, "contradiction": p_con},
                "nli_model": nli_out.get("model"),
                "nli_latency_ms": float(nli_out.get("latency_ms") or 0.0),
                "nli_cost_usd": nli_out.get("cost_usd", 0.0),
            }
            if lbl == "contradiction" or p_con >= nli_contradiction_threshold:
                return False, f"nli_contradiction:p_con={p_con:.3f}", meta
            if p_ent < eff_ent_th:
                return False, f"nli_unsupported:{lbl}:p_ent={p_ent:.3f}", meta
            return True, f"nli_entailed:p_ent={p_ent:.3f}", meta

    if entailment_mode == "judge_model" and judge_client is not None:
        verdict, j_reason = _judge_claim_entailment(judge_client, clean, cited_chunks)
        if verdict is not None:
            if not verdict:
                return False, f"judge_rejected:{j_reason}", {"overlap": round(overlap, 3), "judge_entailed": False}
            if strict and overlap < 0.25:
                return False, "low_lexical_support_under_strict_mode", {"overlap": round(overlap, 3), "judge_entailed": True}
            return True, f"judge_entailed:{j_reason}", {"overlap": round(overlap, 3), "judge_entailed": True}

    return True, "entailed_lexical_and_polarity", {"overlap": round(overlap, 3), "polarity_conflict": False}


def check_question_coverage(
    question: str,
    verified_segments: List[Dict[str, Any]],
    unanswered_parts: List[str],
) -> Tuple[bool, List[str]]:
    """
    Layer 4: For multi-clause questions (e.g. comparisons / 'X and Y'), ensure each distinct
    clause's topic keywords are either answered in verified_segments or declared in unanswered_parts.
    """
    q = (question or "").strip()
    if not q:
        return True, []

    clauses = [c.strip() for c in re.split(r"\s+(?:and|vs\.?|versus)\s+|;\s*|\?\s*", q, flags=re.IGNORECASE) if len(c.strip()) >= 6]
    if len(clauses) <= 1:
        return True, []

    answered_toks: Set[str] = set()
    for seg in verified_segments:
        answered_toks |= _tokenize_content(seg.get("text") or "")
    for up in unanswered_parts:
        answered_toks |= _tokenize_content(up)

    uncovered: List[str] = []
    for cl in clauses:
        cl_toks = _tokenize_content(cl) - {"compare", "difference", "between", "policy", "tell", "give", "what", "both"}
        if not cl_toks:
            continue
        if not (cl_toks & answered_toks):
            fuzzy_hit = any(
                len(ct) >= 5
                and ct.isalpha()
                and difflib.get_close_matches(ct, [w for w in answered_toks if len(w) >= 4 and w.isalpha()], n=1, cutoff=0.80)
                for ct in cl_toks
            )
            if not fuzzy_hit:
                uncovered.append(cl)

    return len(uncovered) == 0, uncovered


def _strip_unsupported_citation_markers(text: str, bad_ids: Set[int]) -> str:
    """Remove unsupported [chunk_id] markers from text cleanly without mangling spacing/punctuation."""
    if not text or not bad_ids:
        return text

    def _repl(m: re.Match) -> str:
        ids = [int(p.strip()) for p in m.group(1).split(",") if p.strip().isdigit()]
        kept = [str(cid) for cid in ids if cid not in bad_ids]
        if not kept:
            return ""
        return "[" + ", ".join(kept) + "]"

    cleaned = _CITATION_GROUP_RE.sub(_repl, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;!?])", r"\1", cleaned)
    return cleaned.strip()


def verify_generated_answer(
    question: str,
    raw_output: str,
    primary_chunks: List[Dict[str, Any]],
    gate_decision: str = "pass",
    cfg: Optional[VerifierConfig] = None,
    judge_client: Any = None,
    require_quote_when_structured: bool = True,
    known_unanswered: Optional[List[str]] = None,
    nli_model: Any = None,
) -> Dict[str, Any]:
    """
    Run all verification layers over `raw_output` against primary prompt chunks (`context_only` excluded),
    including per-citation support verification & unsupported citation pruning.
    """
    v_cfg = cfg or resolve_verifier_config()
    strict_mode = (gate_decision == "weak_evidence" and v_cfg.strict_weak_evidence) or (v_cfg.mode == "hardened" and gate_decision == "weak_evidence")

    from indexing.injection_detector import is_chunk_quarantined

    parsed = parse_structured_answer(raw_output or "")
    quarantined_ids: Set[int] = {
        int(c["chunk_id"]) for c in primary_chunks if c.get("chunk_id") is not None and is_chunk_quarantined(c)
    }
    primary_by_id: Dict[int, Dict[str, Any]] = {
        int(c["chunk_id"]): c
        for c in primary_chunks
        if c.get("chunk_id") is not None and int(c["chunk_id"]) not in quarantined_ids
    }

    segments = parsed.get("answer_segments") or []
    unanswered_parts = list(parsed.get("unanswered_parts") or [])
    for kp in (known_unanswered or []):
        kp_s = str(kp).strip()
        if kp_s and kp_s.lower() not in {u.lower() for u in unanswered_parts}:
            unanswered_parts.append(kp_s)
    is_json_mode = bool(parsed.get("parsed_json"))

    verified_segments: List[Dict[str, Any]] = []
    failed_claims: List[Dict[str, Any]] = []
    claim_grounding: List[Dict[str, Any]] = []
    invalid_citations: List[int] = []
    unsupported_citations: List[int] = []
    pruned_citations: List[Dict[str, Any]] = []
    valid_ids: Set[int] = set()
    nli_calls = 0
    nli_latency_ms = 0.0
    nli_cost_usd = 0.0

    if not segments and not unanswered_parts:
        return {
            "passed": False,
            "mode": v_cfg.mode,
            "entailment_mode": v_cfg.entailment_mode,
            "strict_mode": strict_mode,
            "parsed_json": is_json_mode,
            "parsed": parsed,
            "verified_segments": [],
            "failed_claims": [{"claim": (raw_output or "")[:200], "reasons": ["empty_or_unparseable_output"]}],
            "unanswered_parts": unanswered_parts,
            "valid_ids": [],
            "invalid_citations": [],
            "unsupported_citations": [],
            "pruned_citations": [],
            "nli_telemetry": {"calls": 0, "latency_ms": 0.0, "cost_usd": 0.0},
            "coverage": {"covered": False, "uncovered_parts": [question]},
            "claim_grounding": [],
            "reasons": ["empty_or_unparseable_output"],
        }

    for seg in segments:
        seg_text = (seg.get("text") or "").strip()
        seg_claims = seg.get("claims") or []
        seg_cited_ids: List[int] = []

        # Allow explicit refusal-only segment ONLY when no cited claims are present
        has_cited_claim = any(
            isinstance(cl, dict) and _normalize_chunk_id(cl.get("chunk_id")) is not None
            for cl in seg_claims
        )
        if (not has_cited_claim) and re.search(
            r"\b(?:not\s+found\s+in\s+the\s+knowledge\s+base|context\s+does\s+not\s+contain|information\s+is\s+not\s+available)\b",
            _strip_citations(seg_text),
            re.IGNORECASE,
        ) and not extract_claim_fact_tokens(seg_text)["numbers"]:
            if seg_text not in unanswered_parts:
                unanswered_parts.append(_strip_citations(seg_text))
            claim_grounding.append({
                "sentence": seg_text,
                "cited_ids": [],
                "supported": True,
                "matched_chunk_ids": [],
                "reason": "explicit_abstention",
            })
            continue

        if not seg_claims:
            failed_claims.append({
                "claim": seg_text,
                "chunk_id": None,
                "reasons": ["missing_citation_and_claims"],
            })
            claim_grounding.append({
                "sentence": seg_text,
                "cited_ids": [],
                "supported": False,
                "matched_chunk_ids": [],
                "reason": "missing_citation_and_claims",
            })
            continue

        # Verify each claim+citation pair individually, grouping by normalized assertion text
        # so multi-citation answers prune individual unsupported citations when >=1 citation supports the assertion.
        assertions: Dict[str, List[Dict[str, Any]]] = {}
        assertion_order: List[str] = []
        inline_cids_in_seg: List[int] = []
        for grp_m in _CITATION_GROUP_RE.finditer(seg_text):
            for tok in grp_m.group(1).split(","):
                tok = tok.strip()
                if tok.isdigit() and int(tok) not in inline_cids_in_seg:
                    inline_cids_in_seg.append(int(tok))

        for cl in seg_claims:
            cl_text = (cl.get("claim") or seg_text).strip()
            norm_key = _normalize_text(_strip_citations(cl_text)) or _normalize_text(_strip_citations(seg_text))
            cid = _normalize_chunk_id(cl.get("chunk_id"))
            quote = (cl.get("quote") or "").strip()
            cl_reasons: List[str] = []

            if cid is None or cid not in primary_by_id:
                if cid is not None and cid not in invalid_citations:
                    invalid_citations.append(cid)
                if cid in quarantined_ids:
                    cl_reasons.append(f"quarantined_chunk_not_citable_{cid}")
                else:
                    cl_reasons.append("missing_or_invalid_chunk_id" if cid is None else f"invalid_chunk_id_{cid}")
            else:
                target_chunk = primary_by_id[cid]
                cited_chunks = [target_chunk]

                if is_json_mode and require_quote_when_structured and not quote:
                    cl_reasons.append("missing_verbatim_quote")
                elif quote:
                    q_ok, q_reason = verify_quote_in_chunk(quote, target_chunk)
                    if not q_ok:
                        cl_reasons.append(q_reason)

                l2_text = cl_text if cl_text else seg_text
                f_ok, missing_facts = verify_entities_and_numbers(l2_text, cited_chunks)
                if not f_ok:
                    cl_reasons.append("unsupported_facts:" + ",".join(missing_facts[:12]))

                if len(seg_claims) == 1 and seg_text and seg_text != l2_text:
                    seg_chunks = list(cited_chunks)
                    for grp_m in _CITATION_GROUP_RE.finditer(seg_text):
                        for tok in grp_m.group(1).split(","):
                            tok = tok.strip()
                            if tok.isdigit():
                                scid = int(tok)
                                if scid in primary_by_id and primary_by_id[scid] not in seg_chunks:
                                    seg_chunks.append(primary_by_id[scid])
                    sf_ok, s_missing = verify_entities_and_numbers(seg_text, seg_chunks)
                    if not sf_ok:
                        cl_reasons.append("unsupported_segment_facts:" + ",".join(s_missing[:12]))

                eff_entail_mode = (
                    "deterministic_polarity"
                    if (cl_reasons and v_cfg.entailment_mode in ("nli_model", "nli", "judge_model"))
                    else v_cfg.entailment_mode
                )
                e_ok, e_reason, e_meta = verify_claim_entailment(
                    l2_text,
                    cited_chunks,
                    strict=strict_mode,
                    entailment_mode=eff_entail_mode,
                    judge_client=judge_client,
                    quote=quote,
                    nli_model=nli_model,
                    nli_entailment_threshold=v_cfg.nli_entailment_threshold,
                    nli_contradiction_threshold=v_cfg.nli_contradiction_threshold,
                    nli_model_name=v_cfg.nli_model_name,
                )
                if "nli_latency_ms" in e_meta:
                    nli_calls += 1
                    nli_latency_ms += float(e_meta.get("nli_latency_ms") or 0.0)
                    if e_meta.get("nli_cost_usd"):
                        nli_cost_usd += float(e_meta["nli_cost_usd"])
                if not e_ok:
                    cl_reasons.append(e_reason)

            if norm_key not in assertions:
                assertions[norm_key] = []
                assertion_order.append(norm_key)
            assertions[norm_key].append({
                "raw_claim": cl,
                "claim": cl_text,
                "chunk_id": cid,
                "quote": quote,
                "reasons": cl_reasons,
                "passed": (len(cl_reasons) == 0),
            })

        seg_ok = True
        kept_claims_for_seg: List[Dict[str, Any]] = []
        seg_bad_cids_to_strip: Set[int] = set()

        for nk in assertion_order:
            items = assertions[nk]
            passing = [it for it in items if it["passed"]]
            failing = [it for it in items if not it["passed"]]
            if passing and (v_cfg.citation_support_pruning or not failing):
                for it in passing:
                    cid = it["chunk_id"]
                    if cid is not None:
                        valid_ids.add(cid)
                        if cid not in seg_cited_ids:
                            seg_cited_ids.append(cid)
                    kept_claims_for_seg.append(it["raw_claim"])
                for it in failing:
                    bad_cid = it["chunk_id"]
                    if bad_cid is not None:
                        seg_bad_cids_to_strip.add(bad_cid)
                        if bad_cid in primary_by_id and bad_cid not in unsupported_citations:
                            unsupported_citations.append(bad_cid)
                        pruned_citations.append({
                            "chunk_id": bad_cid,
                            "claim": it["claim"],
                            "reasons": it["reasons"],
                        })
            else:
                seg_ok = False
                for it in failing:
                    cid = it["chunk_id"]
                    if cid is not None and cid in primary_by_id:
                        if cid not in unsupported_citations:
                            unsupported_citations.append(cid)
                    failed_claims.append({
                        "claim": it["claim"],
                        "chunk_id": cid,
                        "quote": it["quote"],
                        "reasons": it["reasons"],
                    })

        # Also check any stray inline [cid] in seg_text that was never validated by seg_claims
        if seg_ok and v_cfg.citation_support_pruning:
            for icid in inline_cids_in_seg:
                if icid not in seg_cited_ids and icid not in seg_bad_cids_to_strip:
                    if icid in primary_by_id:
                        # Test per-citation support of seg_text against this chunk
                        t_ch = primary_by_id[icid]
                        f_ok_i, _ = verify_entities_and_numbers(seg_text, [t_ch])
                        eff_inline_mode = (
                            "deterministic_polarity"
                            if (not f_ok_i and v_cfg.entailment_mode in ("nli_model", "nli", "judge_model"))
                            else v_cfg.entailment_mode
                        )
                        e_ok_i, e_r_i, e_m_i = verify_claim_entailment(
                            seg_text, [t_ch], strict=strict_mode,
                            entailment_mode=eff_inline_mode,
                            judge_client=judge_client,
                            nli_model=nli_model,
                            nli_entailment_threshold=v_cfg.nli_entailment_threshold,
                            nli_contradiction_threshold=v_cfg.nli_contradiction_threshold,
                            nli_model_name=v_cfg.nli_model_name,
                        )
                        if "nli_latency_ms" in e_m_i:
                            nli_calls += 1
                            nli_latency_ms += float(e_m_i.get("nli_latency_ms") or 0.0)
                        if f_ok_i and e_ok_i:
                            valid_ids.add(icid)
                            seg_cited_ids.append(icid)
                        else:
                            seg_bad_cids_to_strip.add(icid)
                            if icid not in unsupported_citations:
                                unsupported_citations.append(icid)
                            pruned_citations.append({
                                "chunk_id": icid,
                                "claim": _strip_citations(seg_text),
                                "reasons": [e_r_i if f_ok_i else "unsupported_inline_citation"],
                            })
                    else:
                        if icid not in invalid_citations:
                            invalid_citations.append(icid)
                        seg_bad_cids_to_strip.add(icid)

        updated_seg_text = _strip_unsupported_citation_markers(seg_text, seg_bad_cids_to_strip) if seg_bad_cids_to_strip else seg_text
        claim_grounding.append({
            "sentence": updated_seg_text,
            "cited_ids": seg_cited_ids,
            "supported": seg_ok,
            "matched_chunk_ids": seg_cited_ids if seg_ok else [],
            "pruned_citations": sorted(seg_bad_cids_to_strip),
        })
        if seg_ok:
            verified_segments.append({
                "text": updated_seg_text,
                "claims": kept_claims_for_seg or seg_claims,
            })

    # Multi-claim segment sanity: check segment text numbers against union of valid segment chunks
    # already handled for single-claim segments above; handle multi-claim segments cleanly too:
    checked_verified: List[Dict[str, Any]] = []
    for seg in verified_segments:
        cids = [_normalize_chunk_id(cl.get("chunk_id")) for cl in seg.get("claims") or []]
        seg_text_val = seg.get("text") or ""
        for grp_m in _CITATION_GROUP_RE.finditer(seg_text_val):
            for tok in grp_m.group(1).split(","):
                tok = tok.strip()
                if tok.isdigit() and int(tok) not in cids:
                    cids.append(int(tok))
        seg_chunks = [primary_by_id[cid] for cid in cids if cid in primary_by_id]
        sf_ok, s_missing = verify_entities_and_numbers(seg_text_val, seg_chunks)
        if not sf_ok:
            failed_claims.append({
                "claim": seg.get("text") or "",
                "chunk_id": cids[0] if cids else None,
                "reasons": ["unsupported_segment_facts:" + ",".join(s_missing[:6])],
            })
        else:
            checked_verified.append(seg)
    verified_segments = checked_verified

    # Layer 4: Coverage check
    cov_ok, uncovered_parts = check_question_coverage(question, verified_segments, unanswered_parts)
    reasons: List[str] = []
    if failed_claims:
        for fc in failed_claims:
            reasons.extend(fc.get("reasons") or [])
    if invalid_citations:
        reasons.append(f"invalid_citations:{invalid_citations}")
    if not verified_segments and not unanswered_parts:
        reasons.append("no_verified_claims")
    if not cov_ok:
        reasons.append("uncovered_question_parts")

    passed = (len(failed_claims) == 0) and (len(invalid_citations) == 0) and cov_ok and (len(verified_segments) > 0 or len(unanswered_parts) > 0)

    return {
        "passed": passed,
        "mode": v_cfg.mode,
        "entailment_mode": v_cfg.entailment_mode,
        "strict_mode": strict_mode,
        "parsed_json": is_json_mode,
        "parsed": {"answer_segments": verified_segments, "unanswered_parts": unanswered_parts},
        "verified_segments": verified_segments,
        "failed_claims": failed_claims,
        "unanswered_parts": unanswered_parts,
        "valid_ids": sorted(valid_ids),
        "invalid_citations": invalid_citations,
        "unsupported_citations": unsupported_citations,
        "pruned_citations": pruned_citations,
        "nli_telemetry": {
            "calls": nli_calls,
            "latency_ms": round(nli_latency_ms, 2),
            "cost_usd": round(nli_cost_usd, 6),
        },
        "coverage": {"covered": cov_ok, "uncovered_parts": uncovered_parts},
        "claim_grounding": claim_grounding,
        "reasons": list(dict.fromkeys(reasons)),
    }


def build_regeneration_prompt(
    base_prompt: str,
    failed_claims: List[Dict[str, Any]],
    uncovered_parts: List[str],
    strict: bool = False,
) -> str:
    """Build a strict single-retry regeneration prompt feeding back failed claims."""
    issues = []
    for fc in failed_claims[:6]:
        issues.append(f"- Claim: {(fc.get('claim') or '')[:180]} | Rejection reasons: {', '.join(fc.get('reasons') or [])}")
    if uncovered_parts:
        issues.append(f"- Uncovered question parts (answer ONLY from chunks or place in unanswered_parts): {', '.join(uncovered_parts)}")
    strict_note = (
        "\nEVIDENCE IS WEAK: Include ONLY verbatim facts explicitly supported by primary <chunk> tags; "
        "omit any extrapolation."
        if strict
        else ""
    )
    feedback = (
        "\n\n[VERIFICATION FAILURE FEEDBACK — REGENERATE STRICTLY]\n"
        "Your previous draft failed factuality verification for the following claims:\n"
        + ("\n".join(issues) if issues else "- Citations or quotes could not be verified.")
        + strict_note
        + "\nFix rules:\n"
        "1. Remove EVERY unsupported number, date, ID, entity, or claim not verbatim-supported by primary <chunk> tags.\n"
        "2. Copy exact `quote` substrings verbatim from the cited <chunk> text.\n"
        "3. Put any part of the question not answered by the chunks into `unanswered_parts`.\n"
        "Return ONLY valid JSON matching the required schema."
    )
    return base_prompt + feedback


def build_fail_safe_answer(
    verified_segments: List[Dict[str, Any]],
    unanswered_parts: List[str],
    failed_claims: List[Dict[str, Any]],
) -> Tuple[Optional[str], bool]:
    """
    Construct fail-safe response when verification STILL fails after regeneration.
    Returns `(answer_text_or_None, abstained_completely)`.
    NEVER ships unverified claims, numbers, or entities as fact.
    """
    valid_ids = {
        _normalize_chunk_id(cl.get("chunk_id"))
        for seg in verified_segments
        for cl in (seg.get("claims") or [])
        if _normalize_chunk_id(cl.get("chunk_id")) is not None
    }
    if verified_segments and valid_ids:
        clean_unans = [u for u in (unanswered_parts or []) if str(u).strip()]
        partial = render_structured_answer(
            {"answer_segments": verified_segments, "unanswered_parts": clean_unans},
            valid_chunk_ids=valid_ids,
        )
        return partial, False

    # Zero verified claims remain -> abstain completely (do not ship hallucinated prose)
    return None, True
