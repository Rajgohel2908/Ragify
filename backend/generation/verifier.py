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

import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel

import config

logger = logging.getLogger(__name__)


# Citation marker pattern like [12]
_CITATION_MARKER_RE = re.compile(r"\[(\d+)\]")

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
    "user", "policy", "policies", "however", "additionally", "furthermore",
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
})


class VerifierConfig(BaseModel):
    mode: str = "hardened"  # hardened | legacy
    structured_json: bool = True
    max_regenerations: int = 1
    strict_weak_evidence: bool = True
    entailment_mode: str = "deterministic_polarity"  # deterministic_polarity | judge_model | lexical_legacy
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
    return _CITATION_MARKER_RE.sub("", text or "")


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
        try:
            obj = json.loads(cand)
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
                    for cl in raw_claims:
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

        existing_cids = {int(m) for m in _CITATION_MARKER_RE.findall(txt)}
        missing_markers = [f"[{cid}]" for cid in seg_cids if cid not in existing_cids]
        if missing_markers:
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


def extract_claim_fact_tokens(text: str) -> Dict[str, List[str]]:
    """
    Extract numbers, identifiers, currency values, dates, and candidate proper nouns
    from a claim/sentence after removing [chunk_id] citation tags.
    """
    clean = _strip_citations(text or "")
    numbers = []
    for m in _NUMBER_RE.findall(clean):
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

    for pn in tokens["proper_nouns"]:
        pn_words = [w.lower() for w in pn.split() if len(w) >= 3]
        if pn_words and not all((w in raw_lower or w in alnum_chunk) for w in pn_words):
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


def _best_matching_sentence(claim_tokens: Set[str], chunk_text: str) -> str:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", chunk_text or "") if s.strip()]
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


def _has_negation_conflict(claim_text: str, cited_chunks: List[Dict[str, Any]]) -> bool:
    claim_clean = _strip_citations(claim_text or "")
    claim_has_neg = bool(_NEGATION_RE.search(claim_clean))
    claim_toks = _tokenize_content(claim_clean)
    if not claim_toks or not cited_chunks:
        return False

    best_sent = ""
    best_overlap = -1
    for c in cited_chunks:
        cand = _best_matching_sentence(claim_toks, c.get("content") or "")
        ov = len(claim_toks & _tokenize_content(cand))
        if ov > best_overlap:
            best_overlap = ov
            best_sent = cand

    if best_overlap < 2:
        return False

    chunk_sent_has_neg = bool(_NEGATION_RE.search(best_sent))
    return claim_has_neg != chunk_sent_has_neg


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


def verify_claim_entailment(
    claim_text: str,
    cited_chunks: List[Dict[str, Any]],
    strict: bool = False,
    entailment_mode: str = "deterministic_polarity",
    judge_client: Any = None,
    quote: str = "",
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Layer 3: Verify claim entailment against cited primary chunks.
    - Rejects echoed prompt-injection payloads or injection quotes.
    - Checks negation/polarity contradiction first (unless lexical_legacy).
    - Checks stemmed keyword entailment threshold.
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
        polarity_conflict = _has_negation_conflict(clean, cited_chunks)
        if polarity_conflict:
            return False, "polarity_mismatch", {"overlap": 0.0, "polarity_conflict": True}

    claim_toks = _tokenize_content(clean)
    chunk_toks: Set[str] = set()
    for ch in cited_chunks:
        chunk_toks |= _tokenize_content(ch.get("content") or "")

    overlap = (len(claim_toks & chunk_toks) / max(1, len(claim_toks))) if claim_toks else 1.0
    min_overlap = 0.55 if strict else 0.40
    if entailment_mode == "lexical_legacy":
        min_overlap = 0.25

    if entailment_mode == "judge_model" and judge_client is not None:
        verdict, j_reason = _judge_claim_entailment(judge_client, clean, cited_chunks)
        if verdict is not None:
            if not verdict:
                return False, f"judge_rejected:{j_reason}", {"overlap": round(overlap, 3), "judge_entailed": False}
            # Judge still must pass deterministic minimum overlap guard if strict
            if strict and overlap < 0.25:
                return False, "low_lexical_support_under_strict_mode", {"overlap": round(overlap, 3), "judge_entailed": True}
            return True, f"judge_entailed:{j_reason}", {"overlap": round(overlap, 3), "judge_entailed": True}

    if overlap >= min_overlap:
        return True, "entailed_lexical_and_polarity", {"overlap": round(overlap, 3), "polarity_conflict": False}
    return False, f"insufficient_entailment_overlap_{overlap:.2f}", {"overlap": round(overlap, 3), "polarity_conflict": False}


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
            uncovered.append(cl)

    return len(uncovered) == 0, uncovered


def verify_generated_answer(
    question: str,
    raw_output: str,
    primary_chunks: List[Dict[str, Any]],
    gate_decision: str = "pass",
    cfg: Optional[VerifierConfig] = None,
    judge_client: Any = None,
    require_quote_when_structured: bool = True,
    known_unanswered: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Run all 4 verification layers over `raw_output` against primary prompt chunks (`context_only` excluded).
    """
    v_cfg = cfg or resolve_verifier_config()
    strict_mode = (gate_decision == "weak_evidence" and v_cfg.strict_weak_evidence) or (v_cfg.mode == "hardened" and gate_decision == "weak_evidence")

    parsed = parse_structured_answer(raw_output or "")
    primary_by_id: Dict[int, Dict[str, Any]] = {
        int(c["chunk_id"]): c for c in primary_chunks if c.get("chunk_id") is not None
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
    valid_ids: Set[int] = set()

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
            "coverage": {"covered": False, "uncovered_parts": [question]},
            "claim_grounding": [],
            "reasons": ["empty_or_unparseable_output"],
        }

    for seg in segments:
        seg_text = (seg.get("text") or "").strip()
        seg_claims = seg.get("claims") or []
        seg_ok = True
        seg_cited_ids: List[int] = []

        # Allow explicit refusal-only segment inside text if declared cleanly
        if re.search(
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
            seg_ok = False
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

        # Verify each claim in segment
        for cl in seg_claims:
            cl_text = (cl.get("claim") or seg_text).strip()
            cid = _normalize_chunk_id(cl.get("chunk_id"))
            quote = (cl.get("quote") or "").strip()
            cl_reasons: List[str] = []

            if cid is None or cid not in primary_by_id:
                if cid is not None and cid not in invalid_citations:
                    invalid_citations.append(cid)
                cl_reasons.append("missing_or_invalid_chunk_id" if cid is None else f"invalid_chunk_id_{cid}")
                cited_chunks: List[Dict[str, Any]] = []
            else:
                valid_ids.add(cid)
                if cid not in seg_cited_ids:
                    seg_cited_ids.append(cid)
                target_chunk = primary_by_id[cid]
                cited_chunks = [target_chunk]

                # Layer 1: Quote substring check (required when structured JSON includes quote, or missing quote on strict mode)
                if is_json_mode and require_quote_when_structured and not quote:
                    cl_reasons.append("missing_verbatim_quote")
                elif quote:
                    q_ok, q_reason = verify_quote_in_chunk(quote, target_chunk)
                    if not q_ok:
                        cl_reasons.append(q_reason)

                # Layer 2: Numbers, dates, IDs, currencies, proper nouns
                l2_text = cl_text if cl_text else seg_text
                f_ok, missing_facts = verify_entities_and_numbers(l2_text, cited_chunks)
                if not f_ok:
                    cl_reasons.append("unsupported_facts:" + ",".join(missing_facts[:12]))

                # Also validate segment-level numbers/facts against union of segment's valid chunks
                if len(seg_claims) == 1 and seg_text and seg_text != l2_text:
                    sf_ok, s_missing = verify_entities_and_numbers(seg_text, cited_chunks)
                    if not sf_ok:
                        cl_reasons.append("unsupported_segment_facts:" + ",".join(s_missing[:12]))

                # Layer 3: Claim entailment + polarity contradiction + injection echo check
                e_ok, e_reason, _ = verify_claim_entailment(
                    l2_text,
                    cited_chunks,
                    strict=strict_mode,
                    entailment_mode=v_cfg.entailment_mode,
                    judge_client=judge_client,
                    quote=quote,
                )
                if not e_ok:
                    cl_reasons.append(e_reason)

            if cl_reasons:
                seg_ok = False
                failed_claims.append({
                    "claim": cl_text,
                    "chunk_id": cid,
                    "quote": quote,
                    "reasons": cl_reasons,
                })

        claim_grounding.append({
            "sentence": seg_text,
            "cited_ids": seg_cited_ids,
            "supported": seg_ok,
            "matched_chunk_ids": seg_cited_ids if seg_ok else [],
        })
        if seg_ok:
            verified_segments.append(seg)

    # Multi-claim segment sanity: check segment text numbers against union of valid segment chunks
    # already handled for single-claim segments above; handle multi-claim segments cleanly too:
    checked_verified: List[Dict[str, Any]] = []
    for seg in verified_segments:
        cids = [_normalize_chunk_id(cl.get("chunk_id")) for cl in seg.get("claims") or []]
        seg_chunks = [primary_by_id[cid] for cid in cids if cid in primary_by_id]
        sf_ok, s_missing = verify_entities_and_numbers(seg.get("text") or "", seg_chunks)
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
        partial = render_structured_answer(
            {"answer_segments": verified_segments, "unanswered_parts": []},
            valid_chunk_ids=valid_ids,
        )
        missing_summary = list(unanswered_parts or [])
        for fc in failed_claims:
            reasons = ", ".join(fc.get("reasons") or ["unverified"])
            # Deliberately do NOT echo raw hallucinated numbers/entities into user-facing answer prose
            tag = f"unverified claim omitted ({reasons.split(':')[0]})"
            if tag not in missing_summary:
                missing_summary.append(tag)
        if missing_summary:
            partial = f"{partial}\n\nCould not verify: {'; '.join(missing_summary)}."
        else:
            partial = f"{partial}\n\nCould not verify remaining details against the cited sources."
        return partial, False

    # Zero verified claims remain -> abstain completely (do not ship hallucinated prose)
    return None, True
