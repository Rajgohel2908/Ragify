"""
generation/condense.py — Phase H1 Conversation-Aware Query Condensation (F1).

Rewrites follow-up queries containing unresolved references into standalone queries
BEFORE semantic cache lookup, routing, and retrieval. Strictly behind PipelineConfig
(`condense.enabled`, `condense.model`, `condense.max_history_turns`).

Safety invariants:
- Skips condensation (0 LLM calls) when history is empty or the query is already standalone.
- Extracts explicit structured entity carry-over (IDs and category filters) without LLM.
- Validates every rewritten query so all IDs/numbers/quoted strings from the original
  query are preserved verbatim, zero ungrounded IDs/numbers are invented, and user script
  is preserved — otherwise falls back strictly to the original query.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

import config
from evaluation.metrics import extract_fact_tokens_for_grounding
from generation.llm import LLMClient, LLMError, get_llm_client
from routing.context import KBSchemaContext
from routing.features import FilterValueMatch

logger = logging.getLogger(__name__)


class CondenseConfig(BaseModel):
    enabled: bool = True
    model: Optional[str] = None
    max_history_turns: int = 4
    rule_skip_enabled: bool = True


class CondenseResult(BaseModel):
    original_query: str
    standalone_query: str
    did_condense: bool = False
    used_llm: bool = False
    skipped_reason: Optional[str] = None
    validator_passed: bool = True
    validator_reason: Optional[str] = None
    carried_identifiers: List[str] = Field(default_factory=list)
    carried_filters: List[Dict[str, Any]] = Field(default_factory=list)
    carried_tables: List[str] = Field(default_factory=list)
    carried_phrases: List[str] = Field(default_factory=list)


# Strict anaphoric/deictic markers (explicitly avoids common English verbs like 'is'/'in')
_PRONOUN_REF_RE = re.compile(
    r"\b("
    r"it|its|they|them|their|theirs|he|she|him|his|her|hers|"
    r"these|those|there|above|previous|former|latter|"
    r"uski|uska|uske|unka|unki|unke|iska|iski|iske|inhe|unhe|iss|uss|yeh|woh|wahan|vahan"
    r")\b",
    re.IGNORECASE,
)

_ANAPHORIC_THIS_THAT_RE = re.compile(
    r"(?:"
    r"\b(?:for|about|of|to|on|in|by|from|after|before|under|with|does|is|was|did|are)\s+(?:this|that)\b"
    r"|\b(?:this|that)\s+(?:policy|rule|allowance|stipend|leave|approval|limit|target|contract|salary|role|department|fee|period|one|same|topic|document|section|diagram|chart|example)\b"
    r"|^(?:this|that)\b"
    r")",
    re.IGNORECASE,
)

_FOLLOWUP_LEAD_RE = re.compile(
    r"(?:"
    r"^(?:and|also|what\s+about|how\s+about)\b"
    r"|\b(?:elaborate|more\s+details|explain\s+again|in\s+short|with\s+a\s+diagram|draw\s+a\s+diagram|flowchart)\b"
    r")",
    re.IGNORECASE,
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_HINDI_PRONOUN_RE = re.compile(r"(?:उसका|उसकी|उसके|उनका|उनकी|उनके|इसका|इसकी|इसके|वहाँ|वह|यह)")
_GREETING_RE = re.compile(
    r"^\s*(hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|thanks?(?:\s+a\s+lot)?|thank\s+you|bye+|goodbye)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
_ASCII_ID_RE = re.compile(r"\b(?=[A-Za-z0-9_-]*[A-Za-z])(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]+\b")
_QUOTED_STR_RE = re.compile(r'"([^"]{2,})"|\'([^\']{2,})\'')
_CIT_BRACKET_RE = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]")
_ATTR_NUM_PHRASE_RE = re.compile(r"\b(grade|class|semester|year|level)\s+(\d{1,4})\b", re.IGNORECASE)
_COMPARATIVE_REF_RE = re.compile(
    r"\b(?:than\s+(?:that|those)\s+(?:number|count|total|amount|sum|value)|that\s+number|former|latter)\b",
    re.IGNORECASE,
)


def resolve_condense_config(
    pipeline_cfg: Any = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[CondenseConfig] = None,
) -> CondenseConfig:
    """Resolve CondenseConfig from explicit override, eval variant, PipelineConfig.spec, or global defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    if pipeline_cfg is not None:
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec.get("condense"), dict):
            raw.update(spec["condense"])
        elif getattr(pipeline_cfg, "kind", None) == "baseline" and "condense" not in spec:
            # Preserve historical pre-H1 baseline behaviour when A/B testing legacy baseline PipelineConfigs
            raw["enabled"] = False

    if isinstance(variant, dict):
        if isinstance(variant.get("condense"), dict):
            raw.update(variant["condense"])
        if "condense_enabled" in variant:
            raw["enabled"] = bool(variant["condense_enabled"])
        if "condense_model" in variant:
            raw["model"] = variant["condense_model"]
        if "condense_max_history_turns" in variant:
            raw["max_history_turns"] = int(variant["condense_max_history_turns"])
        if "condense_rule_skip_enabled" in variant:
            raw["rule_skip_enabled"] = bool(variant["condense_rule_skip_enabled"])

    return CondenseConfig(
        enabled=bool(raw.get("enabled", config.CONDENSE_ENABLED)),
        model=raw.get("model", config.CONDENSE_MODEL) or None,
        max_history_turns=max(1, int(raw.get("max_history_turns", config.CONDENSE_MAX_HISTORY_TURNS))),
        rule_skip_enabled=bool(raw.get("rule_skip_enabled", getattr(config, "CONDENSE_RULE_SKIP_ENABLED", True))),
    )


def _trim_history(
    history: Optional[List[Dict[str, Any]]],
    max_history_turns: int,
) -> List[Dict[str, str]]:
    if not history:
        return []
    cleaned: List[Dict[str, str]] = []
    for turn in history:
        if not isinstance(turn, dict):
            continue
        content = str(turn.get("content") or "").strip()
        role = str(turn.get("role") or "user").strip().lower()
        if content:
            cleaned.append({"role": role, "content": content})
    max_msgs = max(1, int(max_history_turns)) * 2
    return cleaned[-max_msgs:]


def needs_condensation(
    question: str,
    history: Optional[List[Dict[str, Any]]],
) -> Tuple[bool, str]:
    """
    Cheap rule-based pre-check deciding whether the current query has unresolved
    references needing conversation history. Skips LLM call when False.
    """
    q = (question or "").strip()
    if not q:
        return False, "empty_query"
    if not history or not any(isinstance(h, dict) and str(h.get("content") or "").strip() for h in history):
        return False, "no_history"
    if _GREETING_RE.match(q):
        return False, "greeting"

    if (
        _PRONOUN_REF_RE.search(q)
        or _ANAPHORIC_THIS_THAT_RE.search(q)
        or _FOLLOWUP_LEAD_RE.search(q)
        or _HINDI_PRONOUN_RE.search(q)
    ):
        return True, "unresolved_reference"

    # Very terse fragment without explicit identifier (e.g. "Teachers?", "Duration?")
    words = re.findall(r"[A-Za-z0-9\u0900-\u097f_-]+", q)
    has_explicit_id = bool(_ASCII_ID_RE.search(q))
    if len(words) <= 2 and not has_explicit_id:
        return True, "terse_followup"

    return False, "standalone_query"


def extract_history_entity_carryover(
    question: str,
    history: Optional[List[Dict[str, Any]]],
    context: Optional[KBSchemaContext] = None,
    max_history_turns: int = 4,
) -> Tuple[List[str], List[FilterValueMatch]]:
    """
    Deterministically resolve entities/identifiers from recent history for structured/exact routes.
    Returns empty lists if the current query already contains its own identifier or is standalone.
    """
    need, _ = needs_condensation(question, history)
    if not need:
        return [], []

    if _ASCII_ID_RE.search(question or ""):
        return [], []

    trimmed = _trim_history(history, max_history_turns)
    if not trimmed:
        return [], []

    carried_ids: List[str] = []
    carried_filters: List[FilterValueMatch] = []

    # Scan most recent turns first; take entities from the newest turn carrying relevant context
    for turn in reversed(trimmed):
        text = turn["content"]
        raw_cands = list(dict.fromkeys(_ASCII_ID_RE.findall(text)))
        if raw_cands:
            if context is not None and context.tables:
                hits = list(context.resolve_identifiers(raw_cands))
                if hits:
                    # Map canonical case back from raw_cands when possible
                    hit_lower = {h.lower() for h in hits}
                    carried_ids = [c for c in raw_cands if c.lower() in hit_lower] or hits
                    break
            else:
                # Without schema context, preserve clear code/ID tokens containing hyphens or digits+letters
                strong_ids = [c for c in raw_cands if "-" in c or re.match(r"^[A-Za-z]{2,}\d+$", c)]
                if strong_ids:
                    carried_ids = strong_ids
                    break

    if context is not None and context.tables:
        q_lower = (question or "").lower()
        for turn in reversed(trimmed):
            text = turn["content"]
            if turn.get("role") == "assistant":
                # Ignore deterministic lineage boilerplate like "(computed from 10 active rows of ...)"
                text = re.sub(r"\(?\bcomputed\s+from\s+\d+\s+active\s+rows\b[^)]*\)?", " ", text, flags=re.IGNORECASE)
                text = re.sub(r"\b\d+\s+active\s+rows\b", " ", text, flags=re.IGNORECASE)
            turn_filters: List[FilterValueMatch] = []
            seen_cols = set()
            for sid, table in context.tables.items():
                for col, distinct_vals in table.category_values.items():
                    col_parts = [p.lower() for p in re.split(r"[^a-zA-Z0-9]+", col) if len(p) >= 2]
                    # Skip if current question already mentions a value for this column
                    def _matches_val(target_text: str, v_str: str) -> bool:
                        v_c = v_str.strip()
                        if not v_c:
                            return False
                        if len(v_c) == 1:
                            if not col_parts:
                                return False
                            col_pat = r"(?:" + "|".join(re.escape(cp) for cp in col_parts) + r")"
                            return bool(re.search(r"\b" + col_pat + r"\s*(?:=|is|:)?\s*" + re.escape(v_c) + r"\b", target_text, re.IGNORECASE))
                        if "_" in v_c:
                            pat_u = r"\b" + re.sub(r"_+", r"[\\s_]+", re.escape(v_c)) + r"\b"
                            if re.search(pat_u, target_text, re.IGNORECASE):
                                return True
                        return bool(re.search(r"\b" + re.escape(v_c) + r"\b", target_text, re.IGNORECASE))

                    if any(_matches_val(q_lower, v) for v in distinct_vals if v.strip()):
                        continue
                    for val in distinct_vals:
                        v_clean = val.strip()
                        if not v_clean:
                            continue
                        if _matches_val(text, v_clean):
                            key = (sid, col)
                            if key not in seen_cols:
                                seen_cols.add(key)
                                turn_filters.append(FilterValueMatch(column=col, value=v_clean, source_id=sid))
            if turn_filters:
                carried_filters = turn_filters
                break

    return carried_ids, carried_filters


def extract_history_attr_phrases(
    question: str,
    history: Optional[List[Dict[str, Any]]],
    max_history_turns: int = 4,
) -> List[str]:
    """Extract composite numbered attribute phrases like 'Grade 10' from history when absent from question."""
    need, _ = needs_condensation(question, history)
    if not need or _ASCII_ID_RE.search(question or ""):
        return []
    trimmed = _trim_history(history, max_history_turns)
    if not trimmed:
        return []
    q_low = (question or "").lower()
    existing_attrs = {m.group(1).lower() for m in _ATTR_NUM_PHRASE_RE.finditer(q_low)}
    phrases: List[str] = []
    seen_attrs: set = set()
    for turn in reversed(trimmed):
        for m in _ATTR_NUM_PHRASE_RE.finditer(turn["content"]):
            attr = m.group(1).lower()
            if attr in existing_attrs or attr in seen_attrs:
                continue
            seen_attrs.add(attr)
            phrases.append(m.group(0).strip())
        if phrases:
            break
    return phrases


def validate_condensed_query(
    original: str,
    history_turns: List[Dict[str, str]],
    candidate: str,
) -> Tuple[bool, str]:
    """
    Verify condensed query preserves original IDs/numbers/quotes/script and invents no new IDs/numbers.
    """
    orig = (original or "").strip()
    cand = (candidate or "").strip().strip('"').strip("'").strip()
    if not cand:
        return False, "empty_candidate"
    if cand.upper() == "STANDALONE":
        return False, "standalone_sentinel"
    if len(cand) > max(400, len(orig) * 4, 600):
        return False, "excessive_length"
    if _CIT_BRACKET_RE.search(cand):
        return False, "contains_citations"
    if "\n" in cand:
        cand = " ".join(line.strip() for line in cand.splitlines() if line.strip())

    history_text = " \n ".join(t["content"] for t in history_turns)

    # 1. Every ID and number in condensed query must appear in original query or history
    orig_fact_toks = set(extract_fact_tokens_for_grounding(orig))
    allowed_fact_toks = orig_fact_toks | set(extract_fact_tokens_for_grounding(history_text))
    cand_fact_toks = set(extract_fact_tokens_for_grounding(cand))
    invented_facts = sorted(t for t in cand_fact_toks if t not in allowed_fact_toks)
    if invented_facts:
        return False, f"invented_tokens:{','.join(invented_facts)}"

    allowed_ids = {m.lower() for m in _ASCII_ID_RE.findall(orig + " " + history_text)}
    cand_ids = [m for m in _ASCII_ID_RE.findall(cand) if m.lower() not in allowed_ids]
    if cand_ids:
        return False, f"invented_ids:{','.join(cand_ids)}"

    # 2. Every identifier, number, and quoted string from original must remain in candidate
    cand_lower_nocomma = cand.lower().replace(",", "")
    for orig_tok in orig_fact_toks:
        if orig_tok not in cand_fact_toks and orig_tok not in cand_lower_nocomma:
            return False, f"dropped_original_token:{orig_tok}"

    for m in _QUOTED_STR_RE.finditer(orig):
        qstr = (m.group(1) or m.group(2) or "").strip()
        if qstr and qstr.lower() not in cand.lower():
            return False, f"dropped_quoted_string:{qstr}"

    # 3. Language / script preservation check
    if _DEVANAGARI_RE.search(orig) and not _DEVANAGARI_RE.search(cand):
        return False, "script_mismatch_devanagari_lost"

    return True, "valid"


def _build_condense_prompt(question: str, history_turns: List[Dict[str, str]]) -> str:
    hist_lines = []
    for t in history_turns:
        label = "User" if t["role"] == "user" else "Assistant"
        hist_lines.append(f"{label}: {t['content'][:400]}")
    hist_block = "\n".join(hist_lines)
    return (
        "Rewrite the Follow-up Question into ONE self-contained standalone question using ONLY facts explicitly present in Conversation History.\n"
        "Strict rules:\n"
        "1. Replace pronouns or vague references (it, his, her, that, uski, etc.) with the explicit entity/topic from Conversation History.\n"
        "2. Do NOT answer the question. Output ONLY the rewritten single-line question.\n"
        "3. Do NOT add or invent any new IDs, numbers, dates, or names not in Conversation History or the Follow-up Question.\n"
        "4. Keep all identifiers, numbers, and quoted strings from the Follow-up Question verbatim.\n"
        "5. Keep the exact same language and script as the Follow-up Question (English stays English, Hindi Devanagari stays Hindi, Hinglish stays Hinglish).\n"
        "6. If the Follow-up Question is already standalone and unrelated to history, repeat it unchanged.\n"
        "7. Correct obvious typos in common words (e.g. 'peojects' -> 'projects') while preserving all names, IDs, numbers, and dates verbatim.\n\n"
        f"Conversation History:\n{hist_block}\n\n"
        f"Follow-up Question: {question.strip()}\n"
        "Standalone Question:"
    )


def extract_history_table_carryover(
    question: str,
    history: Optional[List[Dict[str, Any]]],
    context: Optional[KBSchemaContext] = None,
    max_history_turns: int = 4,
) -> List[str]:
    """
    Carry over a structured table entity name from recent turns when the follow-up uses
    pronouns/ellipsis ("which are they?", "list them") and mentions no table or ID of its own.
    """
    if context is None or not context.tables:
        return []
    need, _ = needs_condensation(question, history)
    if not need or _ASCII_ID_RE.search(question or ""):
        return []
    trimmed = _trim_history(history, max_history_turns)
    if not trimmed:
        return []

    q_low = (question or "").lower()
    q_words = set(re.findall(r"[a-z0-9_]+", q_low))

    def _table_terms(tbl_name: str) -> Tuple[str, List[str], str]:
        short = tbl_name.split(":")[-1].strip().rsplit(".", 1)[-1].lower()
        base = short[:-1] if short.endswith("s") and len(short) > 3 else short
        spaced = short.replace("_", " ")
        terms = [short]
        if base != short:
            terms.append(base)
        return short, terms, spaced

    for _, tbl in context.tables.items():
        short, terms, spaced = _table_terms(tbl.source_name)
        if any(t in q_words for t in terms) or (spaced and spaced in q_low):
            return []

    for turn in reversed(trimmed):
        text_low = turn["content"].lower()
        text_words = set(re.findall(r"[a-z0-9_]+", text_low))
        for _, tbl in context.tables.items():
            short, terms, spaced = _table_terms(tbl.source_name)
            if tbl.source_name.lower() in text_low or (spaced and spaced in text_low) or any(t in text_words for t in terms):
                return [short]
    return []


def _deterministic_id_carryover_rewrite(
    question: str,
    carried_ids: List[str],
    carried_filters: List[FilterValueMatch],
    carried_tables: Optional[List[str]] = None,
    carried_phrases: Optional[List[str]] = None,
) -> Optional[str]:
    """Fallback rewrite using only verified history IDs/filters/tables/phrases when LLM condensation is skipped/unavailable."""
    q = (question or "").strip()
    hints: List[str] = list(carried_ids)
    for ph in carried_phrases or []:
        if ph and ph.lower() not in q.lower():
            hints.append(ph)
    for f in carried_filters:
        if f.value and f.value.lower() not in q.lower():
            hints.append(f"{f.column} {f.value}")
    if carried_tables:
        for t in carried_tables:
            if t and t.lower() not in q.lower() and t.replace("_", " ").lower() not in q.lower():
                hints.append(t.replace("_", " ") if "_" in t else t)
    if not hints:
        return None
    suffix = " ".join(hints)
    if suffix.lower() in q.lower():
        return None
    return f"{q} ({suffix})"


def condense_query(
    question: str,
    history: Optional[List[Dict[str, Any]]] = None,
    *,
    llm_client: Optional[LLMClient] = None,
    schema_context: Optional[KBSchemaContext] = None,
    cfg: Optional[CondenseConfig] = None,
    allow_llm: bool = True,
) -> CondenseResult:
    """
    Condense a follow-up query with conversation history into a standalone query,
    plus explicit structured entity carry-over, with strict validation and safe fallback.
    """
    active_cfg = cfg or CondenseConfig(
        enabled=config.CONDENSE_ENABLED,
        model=config.CONDENSE_MODEL,
        max_history_turns=config.CONDENSE_MAX_HISTORY_TURNS,
        rule_skip_enabled=getattr(config, "CONDENSE_RULE_SKIP_ENABLED", True),
    )
    orig = (question or "").strip()

    if not active_cfg.enabled:
        return CondenseResult(
            original_query=orig,
            standalone_query=orig,
            did_condense=False,
            skipped_reason="condense_disabled",
        )

    need, skip_reason = needs_condensation(orig, history)
    if not need:
        return CondenseResult(
            original_query=orig,
            standalone_query=orig,
            did_condense=False,
            skipped_reason=skip_reason,
        )

    trimmed = _trim_history(history, active_cfg.max_history_turns)
    carried_ids, carried_filters = extract_history_entity_carryover(
        orig,
        trimmed,
        context=schema_context,
        max_history_turns=active_cfg.max_history_turns,
    )
    carried_phrases = extract_history_attr_phrases(
        orig,
        trimmed,
        max_history_turns=active_cfg.max_history_turns,
    )
    carried_tables = (
        extract_history_table_carryover(
            orig,
            trimmed,
            context=schema_context,
            max_history_turns=active_cfg.max_history_turns,
        )
        if not carried_ids
        else []
    )
    carried_filter_dicts = [f.model_dump() for f in carried_filters]

    # Phase V6 Rule-Based Condense Skip (safe-only):
    # Skip condenser LLM ONLY when deterministic carryover is provably sufficient without prose rewrite:
    #   1) composite attribute/grade/class phrase carryover (e.g. "Grade 10", "the same grade"), OR
    #   2) terse fragment (<= 4 words) with KB-verified entity/filter carryover, OR
    #   3) structured aggregation whose SQL route uses carried_entity_filters directly (0 prose needed).
    # Normal pronoun follow-ups (e.g. "And what is his annual salary?" >= 5 words) still use LLM
    # condensation when available so semantic cache / retrieval gets a clean natural rewrite.
    # Personal pronoun queries (he/his/she/her) without an explicit DB row ID must use LLM
    # condensation to resolve the person's name rather than appending incidental table/semester values.
    has_person_pronoun = bool(re.search(r"\b(?:he|him|his|she|her|hers)\b", orig, re.IGNORECASE))
    if (
        active_cfg.rule_skip_enabled
        and schema_context is not None
        and (carried_ids or carried_filters or carried_phrases)
        and not _COMPARATIVE_REF_RE.search(orig)
        and not (has_person_pronoun and not carried_ids)
    ):
        is_terse_or_attr = bool(carried_phrases) or (len(orig.split()) <= 4)
        is_structured_mappable = False
        if not is_terse_or_attr and carried_filters:
            from routing.features import extract_features as _extract_feats_for_skip
            _probe_feats = _extract_feats_for_skip(
                orig,
                schema_context,
                carried_entity_filters=carried_filters,
                carried_identifiers=carried_ids,
                rules_version=getattr(config, "ROUTER_RULES_VERSION", "router-rules-v2"),
            )
            is_structured_mappable = bool(_probe_feats.mappable and _probe_feats.aggregation_intent is not None)
        if is_terse_or_attr or is_structured_mappable:
            det_skip_cand = _deterministic_id_carryover_rewrite(
                orig, carried_ids, carried_filters, carried_tables, carried_phrases
            )
            if det_skip_cand:
                ok, val_reason = validate_condensed_query(orig, trimmed, det_skip_cand)
                if ok:
                    return CondenseResult(
                        original_query=orig,
                        standalone_query=det_skip_cand,
                        did_condense=True,
                        used_llm=False,
                        skipped_reason="rule_skip_deterministic_carryover",
                        validator_passed=True,
                        validator_reason=val_reason,
                        carried_identifiers=carried_ids,
                        carried_filters=carried_filter_dicts,
                        carried_tables=carried_tables,
                        carried_phrases=carried_phrases,
                    )

    # Resolve condenser LLM client if enabled and allowed
    condense_llm: Optional[LLMClient] = None
    if allow_llm:
        if llm_client is not None:
            is_mock = getattr(llm_client, "is_mock", False) or getattr(llm_client, "provider", "") == "mock"
            # Do not overwrite caller-injected mock unless response is callable for test simulation
            if not is_mock or callable(getattr(llm_client, "response", None)):
                if active_cfg.model and not is_mock and getattr(llm_client, "model_name", None) != active_cfg.model:
                    try:
                        condense_llm = get_llm_client(model_name=active_cfg.model)
                    except Exception:
                        condense_llm = llm_client
                else:
                    condense_llm = llm_client
        elif active_cfg.model:
            try:
                condense_llm = get_llm_client(model_name=active_cfg.model)
            except Exception:
                condense_llm = None

    if condense_llm is not None:
        prompt = _build_condense_prompt(orig, trimmed)
        try:
            raw_cand = (condense_llm.generate(prompt) or "").strip()
            # Clean optional single line / prefix echoed by model
            if raw_cand.lower().startswith("standalone question:"):
                raw_cand = raw_cand.split(":", 1)[1].strip()
            if "\n" in raw_cand:
                raw_cand = " ".join(line.strip() for line in raw_cand.splitlines() if line.strip())

            ok, val_reason = validate_condensed_query(orig, trimmed, raw_cand)
            if ok:
                changed = raw_cand.strip() != orig
                return CondenseResult(
                    original_query=orig,
                    standalone_query=raw_cand.strip(),
                    did_condense=changed,
                    used_llm=True,
                    validator_passed=True,
                    validator_reason=val_reason,
                    carried_identifiers=carried_ids,
                    carried_filters=carried_filter_dicts,
                    carried_tables=carried_tables,
                    carried_phrases=carried_phrases,
                )

            logger.info("Condense validation rejected rewrite (%s); falling back to original query.", val_reason)
            return CondenseResult(
                original_query=orig,
                standalone_query=orig,
                did_condense=False,
                used_llm=True,
                validator_passed=False,
                validator_reason=val_reason,
                carried_identifiers=carried_ids,
                carried_filters=carried_filter_dicts,
                carried_tables=carried_tables,
                carried_phrases=carried_phrases,
            )
        except LLMError as exc:
            logger.warning("Condense LLM failed (%s); falling back.", exc)

    # No LLM available or skipped: carry over verified entity IDs/filters deterministically without inventing prose
    det_cand = _deterministic_id_carryover_rewrite(orig, carried_ids, carried_filters, carried_tables, carried_phrases)
    if det_cand:
        ok, val_reason = validate_condensed_query(orig, trimmed, det_cand)
        if ok:
            return CondenseResult(
                original_query=orig,
                standalone_query=det_cand,
                did_condense=True,
                used_llm=False,
                skipped_reason="deterministic_entity_carryover",
                validator_passed=True,
                validator_reason=val_reason,
                carried_identifiers=carried_ids,
                carried_filters=carried_filter_dicts,
                carried_tables=carried_tables,
                carried_phrases=carried_phrases,
            )

    return CondenseResult(
        original_query=orig,
        standalone_query=orig,
        did_condense=False,
        used_llm=False,
        skipped_reason="no_llm_or_no_entity_carryover",
        validator_passed=True,
        carried_identifiers=carried_ids,
        carried_filters=carried_filter_dicts,
        carried_tables=carried_tables,
        carried_phrases=carried_phrases,
    )
