"""
routing/features.py — Pure feature extraction for query analysis.

Extracts deterministic query features from question and KBSchemaContext:
- identifier_candidates (letters + digits) and identifier_hits (found in ID columns)
- aggregation_intent {op: count|sum|avg|min|max, matched_phrase} in English/Hinglish
- group_by_hint ("per X", "by X", "each X", "every X", "har X" mapped to category column)
- row_identity_request ("who", "which", "kaun", "kiski")
- comparison_intent and multi_part (2+ ?, 2+ interrogatives, >25 words)
- mapped_columns (camelCase/snake_case splitting, stemming, plural stripping, edit dist <= 1)
- filter_values (1-3 word category value matches)
- mappable flag with diagnostic reason code
"""

import re
from typing import List, Dict, Any, Optional, Tuple, Set
from pydantic import BaseModel, ConfigDict, Field

from retrieval.lexical import tokenize
from routing.context import KBSchemaContext, StructuredTableSchema


class AggregationIntent(BaseModel):
    op: str  # count | sum | avg | min | max
    matched_phrase: str


class ColumnMatch(BaseModel):
    column: str
    source_id: int
    matched_token: str
    role: str


class FilterValueMatch(BaseModel):
    column: str
    value: str
    source_id: int


class QueryFeatures(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str
    identifier_candidates: List[str] = Field(default_factory=list)
    raw_identifier_candidates: List[str] = Field(default_factory=list)
    identifier_hits: List[str] = Field(default_factory=list)
    identifier_pattern_hits: List[str] = Field(default_factory=list)
    aggregation_intent: Optional[AggregationIntent] = None
    group_by_hint: Optional[str] = None
    row_identity_request: bool = False
    comparison_intent: bool = False
    multi_part: bool = False
    mapped_columns: List[ColumnMatch] = Field(default_factory=list)
    filter_values: List[FilterValueMatch] = Field(default_factory=list)
    unmapped_terms: List[str] = Field(default_factory=list)
    top_n: int = 1
    mappable: bool = False
    mappable_reason: str = "uninitialized"
    mapping_confidence: float = 0.0
    filter_status: str = "none"  # none | resolved | unmapped_filter | ambiguous
    unresolved_filters: List[str] = Field(default_factory=list)
    target_source_id: Optional[int] = None
    target_source_ids: List[int] = Field(default_factory=list)
    is_multi_source: bool = False
    target_column: Optional[str] = None
    out_of_scope_signal: bool = False
    out_of_scope_reason: Optional[str] = None
    clarification_needed_signal: bool = False
    clarification_reason: Optional[str] = None
    point_lookup_signal: bool = False


# ── String & Stemming Helpers ────────────────────────────────────────────────

def _extract_table_base_name(source_name: str) -> str:
    """Extract table/entity base name from 'db: public.departments' or 'employees_messy.csv'."""
    raw = (source_name or "").split(":")[-1].strip().lower()
    raw = re.sub(r"\.(?:csv|xlsx?|tsv|json|pdf|docx?|txt)$", "", raw)
    if "." in raw:
        raw = raw.rsplit(".", 1)[-1]
    return raw.strip()


def _naive_stem(word: str) -> str:
    """Strips trailing possessives and naive plural suffixes."""
    w = word.lower().strip()
    if w.endswith("'s") or w.endswith("’s"):
        w = w[:-2]
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 3:
        # e.g., policies -> policy, leaves -> leave / leav
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _split_column_name(name: str) -> List[str]:
    """Splits column names on underscores, spaces, and camelCase transitions."""
    # Split camelCase: e.g. annualLeaves -> annual Leaves, EmployeeID -> Employee ID
    s1 = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', name)
    s2 = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', s1)
    # Split on non-alphanumeric
    parts = re.split(r'[^a-zA-Z0-9]+', s2)
    return [p.lower() for p in parts if p.strip()]


def _levenshtein(s1: str, s2: str) -> int:
    """Compute standard Levenshtein distance between two strings."""
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)

    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = prev[j + 1] + 1
            deletions = curr[j] + 1
            substitutions = prev[j] + (0 if c1 == c2 else 1)
            curr.append(min(insertions, deletions, substitutions))
        prev = curr
    return prev[-1]


# ── Interrogatives & Comparison Patterns ─────────────────────────────────────

INTERROGATIVES = [
    "who", "what", "where", "when", "why", "how", "which", "whom", "whose",
    "kya", "kaun", "kab", "kaha", "kahan", "kyu", "kyun", "kaise", "kitna", "kitne", "kitni"
]

ROW_IDENTITY_RE = re.compile(
    r"\b(who|which|kaun|kiska|kiski|kiske)\b",
    re.IGNORECASE
)

COMPARISON_RE = re.compile(
    r"\b(compare|versus|vs\.?|difference\s+between|better\s+than|tulna|antar)\b"
    r"|\b(?:what|which)\s+(?:are|is)\s+both\b",
    re.IGNORECASE
)

# Phase H6: Generic alphanumeric stoplist (years, quarters, severity tiers, well-known terms)
_GENERIC_ALNUM_STOP_RE = re.compile(
    r"^(?:"
    r"(?:19|20)\d{2}(?:[-_]?q[1-4])?"
    r"|q[1-4](?:[-_]?(?:19|20)?\d{2})?"
    r"|fy\d{2,4}"
    r"|covid[-_]?\d*"
    r"|[pts][0-4]"
    r"|tier[-_]?\d+"
    r"|level[-_]?\d+"
    r"|v\d+(?:\.\d+)?"
    r"|sha\d+"
    r"|utf[-_]?\d*"
    r"|tls\d*"
    r"|fips\d*"
    r"|b2[bc]"
    r"|co2|h2o|2d|3d"
    r"|\d+(?:h|d|w|m|y|k|mb|gb|tb|ms|px)"
    r")$",
    re.IGNORECASE,
)

# Clear greetings/chitchat or explicit off-domain tasks
_CHITCHAT_RE = re.compile(
    r"^\s*(?:hi+|hello|hey|namaste|good\s+(?:morning|afternoon|evening)|"
    r"how\s+are\s+you|who\s+are\s+you|thanks?(?:\s+you)?|bye|ok(?:ay)?)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
_OFF_DOMAIN_TASK_RE = re.compile(
    r"(?:"
    r"\b(?:fifa|world\s+cup|weather\s+forecast|boiling\s+point|travel\s+itinerary|"
    r"plot\s+twist|directed\s+the\s+(?:\d{4}\s+)?film|movie|live\s+exchange\s+rates|"
    r"convert\s+\d+\s+(?:us\s+)?dollars?\s+to|write\s+a\s+python|quick-?sort)\b"
    r")",
    re.IGNORECASE,
)

# Ordered aggregation phrases: checked from most specific to least specific
AGGREGATION_PHRASES: List[Tuple[str, str, re.Pattern]] = [
    # (op, phrase_label, compiled_regex)
    ("avg", "average of", re.compile(r"\b(average\s+of|avg\s+of|mean\s+of)\b", re.IGNORECASE)),
    ("avg", "average", re.compile(r"\b(average|avg|mean|ausat)\b", re.IGNORECASE)),
    ("max", "highest", re.compile(r"\b(highest|maximum|max|sabse\s+zyada|sabse\s+jyada|sabse\s+adhik|adhiktam)\b", re.IGNORECASE)),
    ("min", "lowest", re.compile(r"\b(lowest|minimum|min|sabse\s+kam|nyuntam)\b", re.IGNORECASE)),
    ("count", "how many", re.compile(r"\b(how\s+many|number\s+of|count\s+of|kitne|kitni|kitna|kul\s+sankhya)\b", re.IGNORECASE)),
    ("count", "count", re.compile(r"\b(count|headcount|sankhya)\b", re.IGNORECASE)),
    ("sum", "total", re.compile(r"\b(total|sum\s+of|sum|kul)\b", re.IGNORECASE)),
]

GROUP_BY_RE = re.compile(
    r"\b(?:per|by|each|every|har)\s+([a-zA-Z0-9_\-]+)",
    re.IGNORECASE
)

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "and", "or",
    "not", "have", "has", "had", "do", "does", "did", "can", "could", "shall",
    "should", "will", "would", "may", "might", "must", "there", "their", "this",
    "that", "these", "those", "it", "its", "as", "about", "into", "through",
    "after", "before", "between", "under", "above", "all", "any", "some", "such"
}

QUESTION_WORDS = {
    "who", "what", "where", "when", "why", "how", "which", "whom", "whose",
    "kya", "kaun", "kab", "kaha", "kahan", "kyu", "kyun", "kaise", "kitna", "kitne", "kitni",
    "kiska", "kiski", "kiske"
}

HINGLISH_FUNCTION_WORDS = {
    "mein", "me", "hain", "hai", "ka", "ki", "ke", "ko", "se", "ne", "par", "pe",
    "karein", "karna", "kare", "karta", "hoti", "hota", "hote", "bhi", "toh", "aur",
    "ya", "raha", "rahe", "rahi", "gaya", "gaye", "gayi"
}

GROUP_BY_WORDS = {"per", "by", "each", "every", "har"}

GENERAL_AGG_WORDS = {
    "count", "sum", "total", "average", "avg", "mean", "highest", "lowest",
    "maximum", "minimum", "max", "min", "kul", "sabse", "zyada", "jyada",
    "adhik", "adhiktam", "kam", "nyuntam", "ausat", "sankhya", "headcount",
    "number", "many", "combined", "across", "both",
}

_OVERVIEW_RE = re.compile(
    r"(?:"
    r"\b(?:main\s+takeaways?|takeaways?|main\s+topics?|overview)\b"
    r"|\b(?:summarize|summarise|summary)\b"
    r"|\bwhat\s+(?:do|does)\s+(?:this|these|the|my)\s+(?:tables?|files?|documents?|docs?|sources?|data|dataset)\s+"
    r"(?:try\s+to\s+|tries\s+to\s+)?(?:explain|cover|contain|show|mean)"
    r"|\bwhat\s+(?:files?|documents?|docs?|tables?|sources?)\s+(?:do\s+i\s+have|are\s+(?:there|uploaded|here))"
    r")",
    re.IGNORECASE,
)

META_OVERVIEW_WORDS = {
    "main", "key", "takeaway", "takeaways", "summary", "summarize", "summarise",
    "overview", "topic", "topics", "file", "files", "document", "documents", "doc", "docs",
    "uploaded", "upload", "table", "tables", "source", "sources", "data", "dataset",
    "workspace", "kb", "knowledge", "base", "try", "tries", "trying", "explain", "explaining",
    "describe", "cover", "covering", "contain", "containing", "short", "brief",
    "detail", "details", "info", "information", "across", "my", "me", "i", "we", "our", "us",
    "you", "your", "here", "available", "present", "mean", "content", "contents", "show", "list",
}

_LIST_REQUEST_WORDS = {
    "list", "show", "give", "tell", "describe", "name", "names",
    "short", "brief", "detail", "details", "info", "information",
    "me", "us", "please", "available", "present", "exist", "existing",
}

_V3_SQL_FRAMING_WORDS = {
    "row", "rows", "record", "records", "recorded", "received",
    "currently", "earned", "descending", "ascending", "order", "marked", "same",
}

_LIST_QUERY_RE = re.compile(
    r"(?:"
    r"\b(?:which|what)\s+(?:all|are\s+they|are\s+there)\b"
    r"|\b(?:list|show|name)\s+(?:all|the|all\s+the)\b"
    r"|\bgive\s+me\b.*?\b(?:detail|details|info|information|list)\b"
    r"|\b(?:short|brief)\s+(?:detail|details|summary|info)\b"
    r")",
    re.IGNORECASE,
)


# ── Core Feature Extractor ───────────────────────────────────────────────────

def extract_features(
    question: str,
    context: KBSchemaContext,
    carried_entity_filters: Optional[List[FilterValueMatch]] = None,
    carried_identifiers: Optional[List[str]] = None,
    rules_version: str = "router-rules-v2",
) -> QueryFeatures:
    """
    Extract pure QueryFeatures from question and schema context.
    Deterministic, rule-based, no LLM.
    """
    is_v3 = (rules_version == "router-rules-v3")
    q_clean = question.strip()
    q_lower = q_clean.lower()

    # 1. Identifier Candidates & Hits
    # Candidates are tokens mixing ASCII letters and digits (e.g. E1007, INV-2024-001)
    raw_word_tokens = re.findall(r"\b[A-Za-z0-9_\-]+\b", q_clean)
    raw_candidates: List[str] = []
    candidates: List[str] = []
    for tok in raw_word_tokens:
        has_letter = bool(re.search(r"[A-Za-z]", tok))
        has_digit = bool(re.search(r"[0-9]", tok))
        if has_letter and has_digit:
            raw_candidates.append(tok)
            if not _GENERIC_ALNUM_STOP_RE.match(tok):
                candidates.append(tok)

    raw_unique_candidates = list(dict.fromkeys(raw_candidates))
    unique_candidates = list(dict.fromkeys(candidates))
    identifier_hits = list(context.resolve_identifiers(unique_candidates))
    if carried_identifiers and not identifier_hits:
        for cid in carried_identifiers:
            if cid and cid not in unique_candidates:
                unique_candidates.append(cid)
            if cid and cid not in raw_unique_candidates:
                raw_unique_candidates.append(cid)
        identifier_hits = list(context.resolve_identifiers(unique_candidates))
    identifier_pattern_hits = context.matches_identifier_pattern(unique_candidates)

    # 2. Aggregation Intent
    agg_intent: Optional[AggregationIntent] = None
    is_comparative_diff = bool(
        is_v3 and re.search(r"\bhow\s+many\s+more\b|\bmore\b.+\bthan\s+(?:that|those|\d+)\b", q_lower)
    )
    if not is_comparative_diff:
        for op, label, pat in AGGREGATION_PHRASES:
            m = pat.search(q_clean)
            if m:
                agg_intent = AggregationIntent(op=op, matched_phrase=m.group(0))
                break
        if agg_intent is None and is_v3:
            m_desc = re.search(
                r"\btop\s+\d+\b.*\b(?:descending|desc|highest|largest|most|by)\b|\b(?:descending|highest)\s+order\b.*\btop\s+\d+\b",
                q_clean,
                re.IGNORECASE,
            )
            m_asc = re.search(
                r"\b(?:bottom\s+\d+|top\s+\d+\b.*\b(?:ascending|asc|lowest|smallest))\b",
                q_clean,
                re.IGNORECASE,
            )
            if m_asc:
                agg_intent = AggregationIntent(op="min", matched_phrase=m_asc.group(0))
            elif m_desc:
                agg_intent = AggregationIntent(op="max", matched_phrase=m_desc.group(0))

    # 3. Row Identity Request ("who", "which", "kaun", "kiski")
    row_identity_request = bool(ROW_IDENTITY_RE.search(q_clean))

    # 4. Comparison Intent & Multi-Part
    comparison_intent = bool(COMPARISON_RE.search(q_clean))

    # Strip parenthetical negative hints like "(adjacent to EMP-102)" or "(do not mix with EMP-101 or EMP-103)"
    # when resolving primary entity lookup IDs vs true comparisons.
    q_primary = re.sub(r"\([^)]*(?:adjacent|next\s+to|between|do\s+not\s+mix)[^)]*\)", " ", q_clean, flags=re.IGNORECASE)
    primary_word_tokens = re.findall(r"\b[A-Za-z0-9_\-]+\b", q_primary)
    primary_cands = [
        tok for tok in primary_word_tokens
        if re.search(r"[A-Za-z]", tok) and re.search(r"[0-9]", tok) and not _GENERIC_ALNUM_STOP_RE.match(tok)
    ]
    primary_unique_cands = list(dict.fromkeys(primary_cands))
    primary_id_hits = list(context.resolve_identifiers(primary_unique_cands)) if primary_unique_cands else list(identifier_hits)

    # Multi-part: 2+ ?, 2+ interrogatives, > 25 words, 2+ primary entity IDs, or "both ... and"
    qmark_count = q_clean.count("?")
    interrogative_matches = re.findall(
        r"\b(" + "|".join(INTERROGATIVES) + r")\b",
        q_lower
    )
    word_count = len(q_clean.split())
    has_two_ids = len(primary_id_hits) >= 2 or len(primary_unique_cands) >= 2
    # Wait: single-ID point lookups ("Which city and role are assigned to Siddharth Das EMP-107?") have 1 primary ID and <=1 interrogative
    multi_part = (
        (qmark_count >= 2)
        or (len(interrogative_matches) >= 2)
        or (word_count > 25)
        or comparison_intent
        or has_two_ids
    )
    if primary_id_hits and len(primary_id_hits) == 1:
        identifier_hits = primary_id_hits
        identifier_pattern_hits = context.matches_identifier_pattern(primary_unique_cands) or identifier_pattern_hits
        if not comparison_intent and qmark_count < 2 and len(interrogative_matches) < 2 and word_count <= 25:
            multi_part = False

    # 5. Column Mapping
    # Tokens to match against columns: words from question + lexical tokens
    q_tokens = list(dict.fromkeys(tokenize(q_clean) + [w.lower().strip("""!?,.:;()"'""") for w in q_clean.split()]))
    mapped_columns: List[ColumnMatch] = []
    seen_col_keys: Set[Tuple[int, str]] = set()

    for sid, table in context.tables.items():
        # Match table entity name (e.g. "employees" in employees_messy.csv)
        entity_name = _naive_stem(table.source_name.split(".")[0].split("_")[0])

        for col in table.columns:
            col_parts = _split_column_name(col)
            col_stems = [_naive_stem(p) for p in col_parts]
            full_col_stem = _naive_stem("".join(col_parts))
            role = table.column_roles.get(col, "category")

            matched_tok = None
            for q_tok in q_tokens:
                if len(q_tok) < 2:
                    continue
                q_stem = _naive_stem(q_tok)

                # Direct match with full column name or stem
                if q_stem == full_col_stem or q_tok == col.lower():
                    matched_tok = q_tok
                    break

                # Match any part of column name
                for c_stem in col_stems:
                    if q_stem == c_stem:
                        matched_tok = q_tok
                        break
                    # Edit distance <= 1 for length >= 5
                    if len(q_stem) >= 5 and len(c_stem) >= 5 and _levenshtein(q_stem, c_stem) <= 1:
                        matched_tok = q_tok
                        break

                if matched_tok:
                    break

            if matched_tok:
                key = (sid, col)
                if key not in seen_col_keys:
                    seen_col_keys.add(key)
                    mapped_columns.append(ColumnMatch(
                        column=col,
                        source_id=sid,
                        matched_token=matched_tok,
                        role=role,
                    ))

    # 6. Group By Hint ("per X", "by X", "each X", "every X", "har X")
    group_by_hint: Optional[str] = None
    m_grp = GROUP_BY_RE.search(q_clean)
    if m_grp:
        cand_grp = m_grp.group(1).lower().strip()
        cand_grp_stem = _naive_stem(cand_grp)
        # Check against category columns in structured tables
        for sid, table in context.tables.items():
            for col in table.columns:
                role = table.column_roles.get(col, "category")
                if role in ("category", "free_text", "optional"):
                    col_parts = _split_column_name(col)
                    col_stems = [_naive_stem(p) for p in col_parts]
                    if cand_grp == col.lower() or cand_grp_stem in col_stems:
                        group_by_hint = col
                        break
            if group_by_hint:
                break

    # 7. Filter Values (1-3 word category value matches)
    filter_values: List[FilterValueMatch] = []
    seen_filters: Set[Tuple[int, str, str]] = set()

    for sid, table in context.tables.items():
        for col, distinct_vals in table.category_values.items():
            col_parts = [p.lower() for p in _split_column_name(col) if len(p) >= 2]
            for val in distinct_vals:
                v_clean = val.strip()
                if not v_clean:
                    continue
                matched_val = False
                if len(v_clean) < 2:
                    # Phase V6 (v3): 1-char distinct values (e.g. grade = 'F', Section B) require column prefix
                    if is_v3 and col_parts and v_clean.isalnum():
                        col_pat = r"(?:" + "|".join(re.escape(cp) for cp in col_parts) + r")"
                        pat_1c = r"\b" + col_pat + r"\s*(?:=|is|:)?\s*['\"]?" + re.escape(v_clean) + r"['\"]?\b"
                        if re.search(pat_1c, q_clean, re.IGNORECASE):
                            matched_val = True
                else:
                    if is_v3 and "_" in v_clean:
                        pat_u = r"\b" + re.sub(r"_+", r"[\\s_]+", re.escape(v_clean)) + r"\b"
                        if re.search(pat_u, q_clean, re.IGNORECASE):
                            matched_val = True
                    if not matched_val:
                        pat = r"\b" + re.escape(v_clean) + r"\b"
                        if re.search(pat, q_clean, re.IGNORECASE):
                            matched_val = True
                if matched_val:
                    key = (sid, col, v_clean)
                    if key not in seen_filters:
                        seen_filters.add(key)
                        filter_values.append(FilterValueMatch(
                            column=col,
                            value=v_clean,
                            source_id=sid,
                        ))

    if carried_entity_filters:
        existing_col_keys = {(f.source_id, f.column) for f in filter_values}
        for cf in carried_entity_filters:
            if (cf.source_id, cf.column) not in existing_col_keys:
                key = (cf.source_id, cf.column, cf.value)
                if key not in seen_filters:
                    seen_filters.add(key)
                    filter_values.append(cf)

    # Parse top_n
    top_n = 1
    m_top = re.search(r"\btop\s+(\d+)\b", q_clean, re.IGNORECASE)
    if m_top:
        top_n = min(max(int(m_top.group(1)), 1), 10)

    # 8. Mappability Assessment (single-source + multi-source + confidence + filter status)
    target_source_id: Optional[int] = None
    target_source_ids: List[int] = []
    is_multi_source = False
    target_column: Optional[str] = None
    mappable = False
    mappable_reason = "no_aggregation_intent"
    mapping_confidence = 0.0
    filter_status = "resolved" if filter_values else "none"
    unresolved_filters: List[str] = []
    unmapped_terms: List[str] = []
    clarification_needed_signal = False
    clarification_reason: Optional[str] = None

    # Detect explicit filter phrases that did NOT resolve (e.g. "in MarsDept", "from Atlantis")
    explicit_filt_candidates = re.findall(
        r"\b(?:in|from|at)\s+([A-Z][A-Za-z0-9_\-]{2,}|[a-z0-9_\-]+(?:dept|team|division|city|region))\b",
        q_clean,
    )
    resolved_fvals_lower = {f.value.strip().lower() for f in filter_values}
    resolved_cols_lower = {m.column.strip().lower() for m in mapped_columns}
    struct_sids = context.structured_source_ids
    table_name_tokens: Set[str] = set()
    for sid in struct_sids:
        t_raw = context.tables[sid].source_name.lower()
        for pt in re.findall(r"[a-z0-9_]+", t_raw):
            table_name_tokens.add(pt)
            table_name_tokens.add(_naive_stem(pt))

    for ec in explicit_filt_candidates:
        ec_l = ec.strip().lower()
        if (
            ec_l not in resolved_fvals_lower
            and ec_l not in resolved_cols_lower
            and ec_l not in table_name_tokens
            and ec_l not in {"total", "all", "both", "each", "every"}
        ):
            unresolved_filters.append(ec.strip())

    # Identify explicitly mentioned structured sources
    q_word_stems = {_naive_stem(w) for w in re.findall(r"[a-zA-Z0-9_]+", q_lower)}
    q_raw_tokens = {w for w in re.findall(r"[a-zA-Z0-9_]+", q_lower)}
    name_matched_sids: Set[int] = set()
    for sid in struct_sids:
        t_name = _extract_table_base_name(context.tables[sid].source_name)
        t_full_stem = _naive_stem(t_name)
        t_parts = {_naive_stem(p) for p in re.findall(r"[a-zA-Z0-9]+", t_name)} - {"public", "dbo", "csv", "xlsx", "json"}
        if t_name in q_raw_tokens or t_full_stem in q_word_stems or (t_parts and t_parts.issubset(q_word_stems)):
            name_matched_sids.add(sid)

    if len(struct_sids) == 0:
        mappable_reason = "no_structured_sources"
    elif len(struct_sids) > 1:
        active_sids = set([c.source_id for c in mapped_columns] + [f.source_id for f in filter_values])
        has_multi_phrase = bool(re.search(r"\b(?:across\s+both|combined\s+across|both\s+tables|across\s+all)\b", q_lower))
        if len(name_matched_sids) == 1 and (not active_sids or active_sids.issubset(name_matched_sids) or name_matched_sids.issubset(active_sids)):
            target_source_id = next(iter(name_matched_sids))
            target_source_ids = [target_source_id]
        elif len(name_matched_sids) >= 2 or (has_multi_phrase and len(struct_sids) >= 2):
            multi_sids = sorted(name_matched_sids) if len(name_matched_sids) >= 2 else sorted(struct_sids)
            target_source_ids = multi_sids
            is_multi_source = True
            target_source_id = multi_sids[0]
        elif len(active_sids) == 1:
            target_source_id = next(iter(active_sids))
            target_source_ids = [target_source_id]
        elif len(active_sids & name_matched_sids) == 1:
            target_source_id = next(iter(active_sids & name_matched_sids))
            target_source_ids = [target_source_id]
        else:
            mappable_reason = "multiple_structured_sources_unresolved"
            if agg_intent is not None and not row_identity_request and not identifier_hits:
                shared_cols = [m.source_id for m in mapped_columns]
                if (len(set(shared_cols)) >= 2 or (len(filter_values) > 0 and len({f.source_id for f in filter_values}) >= 2)) and not (
                    is_v3 and (carried_entity_filters or carried_identifiers)
                ):
                    clarification_needed_signal = True
                    clarification_reason = "multiple_structured_sources_unresolved"
    else:
        target_source_id = struct_sids[0]
        target_source_ids = [struct_sids[0]]

    if target_source_id is not None and not is_multi_source:
        table_schema = context.tables[target_source_id]

        col_stems = set()
        for col in table_schema.columns:
            col_stems.add(col.lower())
            col_stems.add(_naive_stem(col.lower()))
            for p in _split_column_name(col):
                col_stems.add(_naive_stem(p))
        raw_tname = _extract_table_base_name(table_schema.source_name)
        col_stems.add(raw_tname)
        col_stems.add(_naive_stem(raw_tname))
        for pt in re.findall(r"[a-zA-Z0-9]+", table_schema.source_name.lower()):
            col_stems.add(_naive_stem(pt))

        cat_val_stems = set()
        for c, vals in table_schema.category_values.items():
            for v in vals:
                for part in re.findall(r"[a-zA-Z0-9]+", v.lower()):
                    cat_val_stems.add(_naive_stem(part))

        table_entity_stems = set()
        for id_c in table_schema.identifier_columns:
            for p in _split_column_name(id_c):
                p_s = _naive_stem(p)
                if p_s not in ("id", "code", "num", "number", "key", "uuid"):
                    table_entity_stems.add(p_s)
        raw_tbl_name = table_schema.source_name.split(":")[-1].strip().split(".")[-1]
        for part in re.findall(r"[a-zA-Z0-9]+", raw_tbl_name.lower()):
            p_s = _naive_stem(part)
            if p_s and p_s not in ("public", "dbo", "csv", "xlsx", "json"):
                table_entity_stems.add(p_s)
        if any("emp" in s for s in table_entity_stems):
            table_entity_stems.add("employee")

        q_words = re.findall(r"[a-zA-Z0-9_]+", q_lower)
        agg_phrase_words = set()
        if agg_intent:
            agg_phrase_words.update(re.findall(r"[a-zA-Z0-9]+", agg_intent.matched_phrase.lower()))

        carryover_pronouns = (
            {"he", "she", "him", "his", "her", "hers", "they", "them", "uski", "uska", "uske", "unka", "unki", "unke", "this", "that", "it", "its"}
            if (carried_entity_filters or carried_identifiers)
            else set()
        )

        fuzzy_hits = 0
        for w in q_words:
            if (
                w in STOPWORDS
                or w in QUESTION_WORDS
                or w in HINGLISH_FUNCTION_WORDS
                or w in GROUP_BY_WORDS
                or w in GENERAL_AGG_WORDS
                or w in agg_phrase_words
                or w in carryover_pronouns
                or (is_v3 and w in _V3_SQL_FRAMING_WORDS)
                or (m_top and w in (str(top_n), "top"))
            ):
                continue

            w_stem = _naive_stem(w)
            matched_col_exact = (w_stem in col_stems) or (w in {c.lower() for c in table_schema.columns})
            matched_col_fuzzy = False
            if not matched_col_exact:
                matched_col_fuzzy = any(
                    len(w_stem) >= 5 and len(cs) >= 5 and _levenshtein(w_stem, cs) <= 1
                    for cs in col_stems
                )
                if matched_col_fuzzy:
                    fuzzy_hits += 1

            matched_cat = (w_stem in cat_val_stems)
            matched_entity = (w_stem in table_entity_stems)

            if not (matched_col_exact or matched_col_fuzzy or matched_cat or matched_entity):
                unmapped_terms.append(w)

        if agg_intent is not None:
            op = agg_intent.op
            all_filters_valid = True
            for f in filter_values:
                if f.source_id == target_source_id and f.column not in table_schema.category_values:
                    all_filters_valid = False
                    break

            grp_valid = True
            if group_by_hint:
                grp_role = table_schema.column_roles.get(group_by_hint, "")
                if grp_role not in ("category", "free_text", "optional") and group_by_hint not in table_schema.columns:
                    grp_valid = False

            if op in ("sum", "avg", "min", "max"):
                numeric_matches = [
                    m for m in mapped_columns
                    if m.source_id == target_source_id and m.column in table_schema.numeric_columns
                ]
                if numeric_matches:
                    target_column = numeric_matches[0].column
                    if len(numeric_matches) > 1 and len({m.column for m in numeric_matches}) > 1:
                        clarification_needed_signal = True
                        clarification_reason = "ambiguous_numeric_columns"

            if unresolved_filters:
                filter_status = "unmapped_filter"
                mappable = False
                mappable_reason = f"unmapped_filter: {unresolved_filters}"
            elif unmapped_terms:
                mappable = False
                mappable_reason = f"unmapped_terms: {unmapped_terms}"
            elif not all_filters_valid:
                filter_status = "unmapped_filter"
                mappable = False
                mappable_reason = "filter_column_not_category"
            elif not grp_valid:
                mappable = False
                mappable_reason = "group_by_not_category_column"
            elif row_identity_request:
                if op in ("max", "min") and target_column:
                    mappable = True
                    mappable_reason = "mappable"
                else:
                    mappable = False
                    mappable_reason = "row_identity_not_supported"
            elif op in ("sum", "avg", "min", "max"):
                if target_column:
                    mappable = True
                    mappable_reason = "mappable"
                else:
                    mappable = False
                    mappable_reason = "no_numeric_column_for_op"
            elif op == "count":
                has_filters = any(f.source_id == target_source_id for f in filter_values)
                has_col_or_entity = any(m.source_id == target_source_id for m in mapped_columns)
                has_entity_in_q = any(_naive_stem(w) in table_entity_stems for w in q_lower.split())

                if has_filters or has_col_or_entity or has_entity_in_q or group_by_hint:
                    mappable = True
                    mappable_reason = "mappable"
                else:
                    mappable = False
                    mappable_reason = "count_missing_filter_or_entity"

            if mappable:
                mapping_confidence = max(0.0, min(1.0, 1.0 - (0.30 * fuzzy_hits) - (0.25 if clarification_needed_signal else 0.0)))
        else:
            list_signal = bool(row_identity_request or _LIST_QUERY_RE.search(q_clean))
            rem_list_unmapped = [w for w in unmapped_terms if w not in _LIST_REQUEST_WORDS]
            # Handle pronouns from deterministic table carryover ("which are they? (departments)")
            rem_list_unmapped = [w for w in rem_list_unmapped if w not in {"they", "them", "those", "these"}]
            all_filters_valid = all(
                f.column in table_schema.category_values
                for f in filter_values if f.source_id == target_source_id
            )
            if (
                list_signal
                and not comparison_intent
                and not identifier_hits
                and not unique_candidates
                and not unresolved_filters
                and all_filters_valid
                and not rem_list_unmapped
            ):
                agg_intent = AggregationIntent(op="list", matched_phrase="list")
                unmapped_terms = []
                mappable = True
                mappable_reason = "mappable_list"
                mapping_confidence = max(0.0, min(1.0, 0.90 - (0.30 * fuzzy_hits)))
            elif row_identity_request:
                mappable = False
                mappable_reason = "row_identity_not_supported"

    elif is_multi_source and target_source_ids and agg_intent is not None:
        op = agg_intent.op
        union_stems: Set[str] = {"worker", "people", "person", "staff", "work", "exist", "specialist"}
        for sid in target_source_ids:
            tbl = context.tables[sid]
            for col in tbl.columns:
                union_stems.add(col.lower())
                union_stems.add(_naive_stem(col.lower()))
                for p in _split_column_name(col):
                    union_stems.add(_naive_stem(p))
            for vals in tbl.category_values.values():
                for v in vals:
                    for pt in re.findall(r"[a-zA-Z0-9]+", str(v).lower()):
                        union_stems.add(_naive_stem(pt))
            tbl_base = tbl.source_name.split(":")[-1].strip().rsplit(".", 1)[0].lower()
            union_stems.add(tbl_base)
            union_stems.add(_naive_stem(tbl_base))
            for pt in re.findall(r"[a-zA-Z0-9]+", tbl.source_name.lower()):
                union_stems.add(_naive_stem(pt))

        agg_pw = set(re.findall(r"[a-zA-Z0-9]+", agg_intent.matched_phrase.lower()))
        ms_unmapped = [
            w for w in re.findall(r"[a-zA-Z0-9_]+", q_lower)
            if w not in STOPWORDS
            and w not in QUESTION_WORDS
            and w not in HINGLISH_FUNCTION_WORDS
            and w not in GROUP_BY_WORDS
            and w not in GENERAL_AGG_WORDS
            and w not in agg_pw
            and _naive_stem(w) not in union_stems
        ]
        if unresolved_filters:
            filter_status = "unmapped_filter"
            mappable = False
            mappable_reason = f"unmapped_filter: {unresolved_filters}"
        elif ms_unmapped:
            unmapped_terms = ms_unmapped
            mappable = False
            mappable_reason = f"unmapped_terms: {ms_unmapped}"
        elif op == "count" and not row_identity_request:
            mappable = True
            mappable_reason = "mappable_multi_source"
            mapping_confidence = 0.90
        elif op in ("sum", "avg", "min", "max") and not row_identity_request:
            per_src_cols = {}
            for sid in target_source_ids:
                tbl = context.tables[sid]
                cand_cols = [m.column for m in mapped_columns if m.source_id == sid and m.column in tbl.numeric_columns]
                if cand_cols:
                    per_src_cols[sid] = cand_cols[0]
            if len(per_src_cols) == len(target_source_ids) and len({c.lower() for c in per_src_cols.values()}) == 1:
                target_column = next(iter(per_src_cols.values()))
                mappable = True
                mappable_reason = "mappable_multi_source"
                mapping_confidence = 0.90
            else:
                mappable = False
                mappable_reason = "ambiguous_or_incompatible_multi_source_columns"
                if not is_v3:
                    clarification_needed_signal = True
                    clarification_reason = mappable_reason

    # 9. Workspace Overview Intent (broad meta-queries over user files/tables, e.g. "main takeaways")
    if (
        agg_intent is None
        and not identifier_hits
        and not unique_candidates
        and not comparison_intent
        and not mapped_columns
        and not filter_values
        and not unresolved_filters
        and _OVERVIEW_RE.search(q_clean)
    ):
        q_overview_words = re.findall(r"[a-zA-Z0-9_]+", q_lower)
        non_meta = [
            w for w in q_overview_words
            if w not in STOPWORDS
            and w not in QUESTION_WORDS
            and w not in HINGLISH_FUNCTION_WORDS
            and w not in META_OVERVIEW_WORDS
        ]
        if not non_meta:
            agg_intent = AggregationIntent(op="overview", matched_phrase="overview")
            unmapped_terms = []
            mappable = True
            mappable_reason = "mappable_overview"
            mapping_confidence = 1.0
            if struct_sids and not target_source_ids:
                target_source_ids = sorted(struct_sids)

    # 10. Out-of-Scope Signal Detection (chitchat or explicit off-domain w/ 0 KB vocab overlap)
    out_of_scope_signal = False
    out_of_scope_reason: Optional[str] = None
    has_kb_struct_hit = bool(identifier_hits or identifier_pattern_hits or mapped_columns or filter_values or mappable)
    if not has_kb_struct_hit and agg_intent is None:
        if _CHITCHAT_RE.match(q_clean):
            out_of_scope_signal = True
            out_of_scope_reason = "greeting_or_chitchat"
        elif _OFF_DOMAIN_TASK_RE.search(q_clean):
            q_content_toks = {
                t for t in re.findall(r"[a-zA-Z]{3,}", q_lower)
                if t not in STOPWORDS and t not in QUESTION_WORDS and t not in HINGLISH_FUNCTION_WORDS
            }
            vocab_overlap = len(q_content_toks & context.kb_vocab) if context.kb_vocab else 0
            if vocab_overlap < 2:
                out_of_scope_signal = True
                out_of_scope_reason = "off_domain_low_kb_vocab_overlap"

    point_lookup_signal = False
    if (
        is_v3
        and agg_intent is None
        and not comparison_intent
        and not multi_part
        and not out_of_scope_signal
        and not clarification_needed_signal
    ):
        has_attr_val_pair = bool(re.search(r"\b(?:grade|class|section|semester|year|level)\s+\d+[a-z]?\b", q_clean, re.IGNORECASE))
        if (mapped_columns and (filter_values or has_attr_val_pair)) or (len(filter_values) >= 1 and has_attr_val_pair):
            point_lookup_signal = True

    return QueryFeatures(
        question=q_clean,
        identifier_candidates=unique_candidates,
        raw_identifier_candidates=raw_unique_candidates,
        identifier_hits=identifier_hits,
        identifier_pattern_hits=identifier_pattern_hits,
        aggregation_intent=agg_intent,
        group_by_hint=group_by_hint,
        row_identity_request=row_identity_request,
        comparison_intent=comparison_intent,
        multi_part=multi_part,
        mapped_columns=mapped_columns,
        filter_values=filter_values,
        unmapped_terms=unmapped_terms,
        top_n=top_n,
        mappable=mappable,
        mappable_reason=mappable_reason,
        mapping_confidence=mapping_confidence,
        filter_status=filter_status,
        unresolved_filters=unresolved_filters,
        target_source_id=target_source_id,
        target_source_ids=target_source_ids,
        is_multi_source=is_multi_source,
        target_column=target_column,
        out_of_scope_signal=out_of_scope_signal,
        out_of_scope_reason=out_of_scope_reason,
        clarification_needed_signal=clarification_needed_signal,
        clarification_reason=clarification_reason,
        point_lookup_signal=point_lookup_signal,
    )
