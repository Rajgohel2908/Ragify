r"""
retrieval/lexical.py — BM25 lexical retriever with lazy per-run caching and pure tokenizer.

Features:
- Pure unit-tested tokenizer preserving identifiers (E1007, E-1007), emails, decimals.
- Strips trailing possessives ('s and typographic ’s) and surrounding punctuation.
- Preserves Devanagari combining marks (no bare \w splitting).
- Small English + Hinglish stopword filtering; drops tokens < 2 characters.
- Query tokens capped at 40.
- Thread-safe LRU cache (capacity 8) for BM25Okapi indices keyed by index_run_id.
- Returns per chunk: bm25 score, rank, matched_terms (up to 5).
- Scores <= 0 are treated as non-matches.
"""

from abc import ABC, abstractmethod
from collections import OrderedDict
import difflib
from typing import List, Dict, Any, Optional, Set, Tuple
import threading
import logging
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session
from sqlalchemy import case, func, text

from db import Chunk, tenant_sql_predicate
from indexing.injection_detector import is_chunk_quarantined

logger = logging.getLogger(__name__)

# Surrounding punctuation to strip from token boundaries (keeping internal - . _ @ intact)
PUNCT_SURROUNDING = """!"#$%&\'()*+,/:;<=>?[\\]^`{|}~ \t\r\n«»“”‘’—–"""

STOPWORDS = {
    # English common stopwords
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have",
    "haven't", "having", "he", "her", "here", "hers", "herself", "him", "himself", "his", "how", "i",
    "if", "in", "into", "is", "isn't", "it", "its", "itself", "let's", "me", "more", "most", "mustn't",
    "my", "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought",
    "our", "ours", "ourselves", "out", "over", "own", "same", "shan't", "she", "should", "shouldn't",
    "so", "some", "such", "than", "that", "the", "their", "theirs", "them", "themselves", "then",
    "there", "these", "they", "this", "those", "through", "to", "too", "under", "until", "up", "very",
    "was", "wasn't", "we", "were", "weren't", "what", "when", "where", "which", "while", "who", "whom",
    "why", "with", "won't", "would", "wouldn't", "you", "your", "yours", "yourself", "yourselves",
    # Hinglish filler words
    "hai", "hain", "ke", "ki", "ka", "ko", "kya", "kyu", "kyun", "se", "aur", "bhi", "yeh", "woh",
    "ho", "hoga", "tha", "thi", "the", "par", "mein", "kar", "kare", "karna", "nahi", "raha", "rahe", "rahi"
}


def tokenize(text: str, max_tokens: Optional[int] = None) -> List[str]:
    """
    Pure tokenizer function:
    1. Lowercase text.
    2. Split on whitespace.
    3. Strip surrounding punctuation and trailing possessives ('s, ’s).
    4. Keep internal - . _ @ characters intact (e.g. E-1007, user@domain.com, 10.5).
    5. Drop tokens under 2 characters.
    6. Drop English and Hinglish stopwords.
    7. Preserve Devanagari combining characters (does not split on unicode word boundaries).
    8. Cap tokens if max_tokens is specified.
    """
    if not text:
        return []

    raw_tokens = text.lower().split()
    tokens: List[str] = []

    for raw in raw_tokens:
        tok = raw.strip(PUNCT_SURROUNDING)
        if not tok:
            continue

        # Strip trailing possessives ('s and ’s)
        if tok.endswith("'s") or tok.endswith("’s"):
            tok = tok[:-2].strip(PUNCT_SURROUNDING)

        # Strip remaining boundary punctuation
        tok = tok.strip(PUNCT_SURROUNDING)

        # Drop tokens under 2 characters
        if len(tok) < 2:
            continue

        # Drop stopwords
        if tok in STOPWORDS:
            continue

        tokens.append(tok)

        # Compound token normalization (e.g. unit-2 <-> unit2)
        if "-" in tok:
            dehyphen = tok.replace("-", "")
            if len(dehyphen) >= 2 and dehyphen not in STOPWORDS and dehyphen != tok:
                tokens.append(dehyphen)
        else:
            import re
            m = re.match(r"^([a-zA-Z]{2,})(\d+)$", tok)
            if m:
                hyphenated = f"{m.group(1)}-{m.group(2)}"
                if hyphenated != tok:
                    tokens.append(hyphenated)

        if max_tokens is not None and len(tokens) >= max_tokens:
            break

    return tokens


class LexicalRetriever(ABC):
    """Abstract interface for lexical retrieval."""

    @abstractmethod
    def invalidate_runs(self, run_ids: List[int]) -> None:
        """Evict cached BM25 indices for deleted or replaced index runs."""
        if not run_ids:
            return
        with self._lock:
            for rid in run_ids:
                self._cache.pop(rid, None)

    def retrieve(
        self,
        db: Session,
        question: str,
        run_ids: List[int],
        top_k: int = 20,
        allowed_chunk_ids: Optional[Set[int]] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve top-k chunks matching question via lexical search."""
        pass


class BM25Retriever(LexicalRetriever):
    """
    BM25Okapi lexical retriever with an in-memory thread-safe LRU cache of indices.
    Cache capacity: 8 runs. Validates a lightweight DB freshness fingerprint
    (bind_id, chunk_count, max_chunk_id, max_source_version) so SourceVersion edits
    or DB resets never serve stale BM25 indices.
    """

    def __init__(self, cache_capacity: int = 8):
        self._capacity = cache_capacity
        # Value: (fingerprint, bm25, chunk_data, tokenized_corpus)
        self._cache: OrderedDict[int, Tuple[Tuple[int, int, int, int, int], BM25Okapi, List[Dict[str, Any]], List[List[str]]]] = OrderedDict()
        self._lock = threading.Lock()

    def _run_freshness_fingerprint(self, db: Session, run_id: int) -> Tuple[int, int, int, int, int]:
        bind_id = id(db.get_bind())
        row = (
            db.query(
                func.count(Chunk.id),
                func.coalesce(func.max(Chunk.id), 0),
                func.coalesce(func.max(Chunk.source_version), 0),
                func.coalesce(func.sum(case((Chunk.quarantined == True, 1), else_=0)), 0),  # noqa: E712
            )
            .filter(Chunk.index_run_id == run_id)
            .first()
        )
        if not row:
            return (bind_id, 0, 0, 0, 0)
        return (bind_id, int(row[0] or 0), int(row[1] or 0), int(row[2] or 0), int(row[3] or 0))

    def _get_or_build_index(
        self,
        db: Session,
        run_id: int,
    ) -> Tuple[BM25Okapi, List[Dict[str, Any]], List[List[str]]]:
        """Fetch or lazily build the BM25 index for a single index run, verifying freshness."""
        fp = self._run_freshness_fingerprint(db, run_id)
        with self._lock:
            cached = self._cache.get(run_id)
            if cached is not None and cached[0] == fp:
                self._cache.move_to_end(run_id)
                return cached[1], cached[2], cached[3]

        # Build index outside the lock to avoid blocking readers of other runs
        chunks = (
            db.query(Chunk)
            .filter(Chunk.index_run_id == run_id)
            .order_by(Chunk.id.asc())
            .all()
        )

        chunk_data = []
        tokenized_corpus = []

        for ch in chunks:
            if is_chunk_quarantined(ch):
                continue
            meta = ch.metadata_ if isinstance(ch.metadata_, dict) else {}
            title_hdr = meta.get("title") or ""
            sec_hdr = getattr(ch, "heading_path", None) or meta.get("heading_path") or ""
            lex_text = " ".join(p for p in (title_hdr, sec_hdr, ch.content) if p)
            toks = tokenize(lex_text)
            tokenized_corpus.append(toks)
            chunk_data.append({
                "chunk_id": ch.id,
                "content": ch.content,
                "metadata": meta,
                "source_id": ch.source_id,
                "document_id": ch.document_id,
                "record_id": ch.record_id,
                "index_run_id": ch.index_run_id,
                "source_version": getattr(ch, "source_version", meta.get("source_version", 1)),
                "section_id": getattr(ch, "section_id", meta.get("section_id")),
                "heading_path": getattr(ch, "heading_path", meta.get("heading_path")),
                "origin": getattr(ch, "origin", meta.get("origin")),
                "origin_confidence": getattr(ch, "origin_confidence", meta.get("origin_confidence")),
                "chunker_version": getattr(ch, "chunker_version", meta.get("chunker_version")),
            })

        # When corpus is empty or tokens empty, BM25Okapi handles it if corpus has at least 1 doc
        # If corpus is completely empty, initialize with dummy doc
        bm25 = BM25Okapi(tokenized_corpus if tokenized_corpus else [["__empty__"]])

        with self._lock:
            cached = self._cache.get(run_id)
            if cached is not None and cached[0] == fp:
                self._cache.move_to_end(run_id)
                return cached[1], cached[2], cached[3]

            if len(self._cache) >= self._capacity:
                self._cache.popitem(last=False)

            self._cache[run_id] = (fp, bm25, chunk_data, tokenized_corpus)
            return bm25, chunk_data, tokenized_corpus

    def invalidate_runs(self, run_ids: List[int]) -> None:
        """Evict cached BM25 indices for deleted or replaced index runs."""
        if not run_ids:
            return
        with self._lock:
            for rid in run_ids:
                self._cache.pop(rid, None)

    def retrieve(
        self,
        db: Session,
        question: str,
        run_ids: List[int],
        top_k: int = 20,
        allowed_chunk_ids: Optional[Set[int]] = None,
    ) -> List[Dict[str, Any]]:
        query_tokens = tokenize(question, max_tokens=40)
        if not query_tokens or not run_ids:
            return []

        scored_candidates: List[Dict[str, Any]] = []

        for run_id in run_ids:
            bm25, chunk_items, tokenized_corpus = self._get_or_build_index(db, run_id)
            if not chunk_items:
                continue

            vocab_alpha: Optional[List[str]] = None
            effective_tokens: List[str] = []
            for tok in query_tokens:
                effective_tokens.append(tok)
                if len(tok) >= 5 and tok.isalpha() and tok not in bm25.idf:
                    if vocab_alpha is None:
                        vocab_alpha = [w for w in bm25.idf if len(w) >= 4 and w.isalpha()]
                    cands = [w for w in vocab_alpha if abs(len(w) - len(tok)) <= 2]
                    matches = difflib.get_close_matches(tok, cands, n=1, cutoff=0.80)
                    if matches and matches[0] not in effective_tokens:
                        effective_tokens.append(matches[0])

            scores = bm25.get_scores(effective_tokens)

            for idx, ch in enumerate(chunk_items):
                score = float(scores[idx])
                # Treat score <= 0 as no match (tiny corpora give zero or negative BM25 scores)
                if score <= 0.0:
                    continue

                cid = ch["chunk_id"]
                if allowed_chunk_ids is not None and cid not in allowed_chunk_ids:
                    continue

                # Find up to 5 matched query terms present in this chunk
                chunk_tokens_set = set(tokenized_corpus[idx])
                matched = []
                for q_tok in effective_tokens:
                    if q_tok in chunk_tokens_set and q_tok not in matched:
                        matched.append(q_tok)
                        if len(matched) == 5:
                            break

                candidate = dict(ch)
                candidate["score"] = round(score, 4)
                candidate["matched_terms"] = matched
                scored_candidates.append(candidate)

        # Sort descending by bm25 score, deterministic tie-breaking by chunk_id ascending
        scored_candidates.sort(key=lambda x: (-x["score"], x["chunk_id"]))

        top_candidates = scored_candidates[:top_k]
        for rank, c in enumerate(top_candidates, start=1):
            c["rank"] = rank

        return top_candidates


class PostgresFTSRetriever(LexicalRetriever):
    """
    PostgreSQL transactional Full-Text Search retriever backed by `chunks.content_tsv` + GIN.
    Transactionally consistent with pgvector, SourceVersion updates, and multi-worker deployments;
    falls back cleanly to BM25Retriever on non-PostgreSQL (SQLite) engines.
    """

    def __init__(self, fallback_bm25: Optional[BM25Retriever] = None):
        self._bm25 = fallback_bm25 or BM25Retriever(cache_capacity=8)

    def invalidate_runs(self, run_ids: List[int]) -> None:
        self._bm25.invalidate_runs(run_ids)

    def retrieve(
        self,
        db: Session,
        question: str,
        run_ids: List[int],
        top_k: int = 20,
        allowed_chunk_ids: Optional[Set[int]] = None,
    ) -> List[Dict[str, Any]]:
        if not run_ids:
            return []
        if allowed_chunk_ids is not None and len(allowed_chunk_ids) == 0:
            return []

        bind = db.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return self._bm25.retrieve(
                db=db,
                question=question,
                run_ids=run_ids,
                top_k=top_k,
                allowed_chunk_ids=allowed_chunk_ids,
            )

        query_tokens = tokenize(question, max_tokens=40)
        if not query_tokens:
            return []

        tenant_sql, tenant_params = tenant_sql_predicate(db)
        where_clauses = [
            "c.index_run_id = ANY(:run_ids)",
            "c.quarantined = FALSE",
            "COALESCE(c.origin_flag, 'clean') <> 'injection_suspect'",
        ]
        if "tenant_id" in tenant_params:
            where_clauses.append("c.tenant_id = :tenant_id")
        elif tenant_sql:
            where_clauses.append(tenant_sql.lstrip(" AND").replace("AND tenant_id", "AND c.tenant_id"))
        params: Dict[str, Any] = {
            "terms": query_tokens,
            "run_ids": list(run_ids),
            "fetch_limit": max(top_k * 3, 40),
            **tenant_params,
        }
        if allowed_chunk_ids is not None:
            where_clauses.append("c.id = ANY(:allowed_ids)")
            params["allowed_ids"] = list(allowed_chunk_ids)

        where_sql = " AND ".join(where_clauses)
        sql = text(f"""
            WITH q AS (
                SELECT NULLIF(array_to_string(
                    ARRAY(
                        SELECT '(' || plainto_tsquery('simple', w)::text || ')'
                        FROM unnest(CAST(:terms AS text[])) AS w
                        WHERE plainto_tsquery('simple', w)::text <> ''
                    ),
                    ' | '
                ), '')::tsquery AS tsq
            )
            SELECT
                c.id, c.index_run_id, c.source_id, c.document_id, c.record_id,
                c.content, c.metadata,
                c.source_version, c.section_id, c.heading_path, c.origin, c.origin_confidence, c.chunker_version,
                ts_rank_cd(c.content_tsv, q.tsq, 32) AS fts_score
            FROM chunks c
            CROSS JOIN q
            WHERE q.tsq IS NOT NULL
              AND {where_sql}
              AND c.content_tsv @@ q.tsq
            ORDER BY fts_score DESC, c.id ASC
            LIMIT :fetch_limit;
        """)
        try:
            with db.begin_nested():
                rows = db.execute(sql, params).fetchall()
        except Exception as exc:
            logger.warning("PG FTS query fell back to BM25 (%s): %s", type(exc).__name__, exc)
            return self._bm25.retrieve(
                db=db,
                question=question,
                run_ids=run_ids,
                top_k=top_k,
                allowed_chunk_ids=allowed_chunk_ids,
            )

        candidates: List[Dict[str, Any]] = []
        for r in rows:
            meta = r.metadata if isinstance(r.metadata, dict) else {}
            title_hdr = meta.get("title") or ""
            sec_hdr = getattr(r, "heading_path", None) or meta.get("heading_path") or ""
            lex_text = " ".join(p for p in (title_hdr, sec_hdr, r.content) if p)
            c_toks = set(tokenize(lex_text))
            matched: List[str] = []
            for qt in query_tokens:
                if qt in c_toks and qt not in matched:
                    matched.append(qt)
                    if len(matched) == 5:
                        break
            base_score = float(r.fts_score or 0.0)
            # Combine PG ts_rank_cd with distinct query-term overlap for clear ranking separation
            combined_score = round(base_score + 0.1 * len(matched), 4)
            if combined_score <= 0.0:
                continue
            candidates.append({
                "chunk_id": r.id,
                "content": r.content,
                "metadata": meta,
                "source_id": r.source_id,
                "document_id": r.document_id,
                "record_id": r.record_id,
                "index_run_id": r.index_run_id,
                "source_version": getattr(r, "source_version", meta.get("source_version", 1)),
                "section_id": getattr(r, "section_id", meta.get("section_id")),
                "heading_path": getattr(r, "heading_path", meta.get("heading_path")),
                "origin": getattr(r, "origin", meta.get("origin")),
                "origin_confidence": getattr(r, "origin_confidence", meta.get("origin_confidence")),
                "chunker_version": getattr(r, "chunker_version", meta.get("chunker_version")),
                "score": combined_score,
                "matched_terms": matched,
            })

        candidates.sort(key=lambda x: (-x["score"], x["chunk_id"]))
        top_candidates = candidates[:top_k]
        for rank, item in enumerate(top_candidates, start=1):
            item["rank"] = rank
        return top_candidates


def correct_query_typos_for_retrieval(
    db: Session,
    question: str,
    run_ids: List[int],
    lexical_retriever: Optional["LexicalRetriever"] = None,
) -> str:
    """
    Correct minor alphabetic typos in retrieval queries against the active KB vocabulary
    so both dense and lexical search find the intended terms (e.g. 'peojects' -> 'projects').
    Never alters identifiers, numbers, short words (<5 chars), or words already in the corpus.
    """
    if not question or not run_ids:
        return question
    bm25_ret: Optional[BM25Retriever] = None
    cand_ret = lexical_retriever or get_lexical_retriever()
    if isinstance(cand_ret, BM25Retriever):
        bm25_ret = cand_ret
    elif hasattr(cand_ret, "_bm25") and isinstance(cand_ret._bm25, BM25Retriever):
        bm25_ret = cand_ret._bm25
    if bm25_ret is None:
        return question

    vocab: Set[str] = set()
    for rid in run_ids:
        try:
            bm25, _, _ = bm25_ret._get_or_build_index(db, rid)
            if bm25 is not None:
                vocab.update(bm25.idf.keys())
        except Exception:
            continue
    if not vocab:
        return question

    vocab_alpha = [w for w in vocab if len(w) >= 4 and w.isalpha()]
    if not vocab_alpha:
        return question

    import re as _re
    def _replace_tok(m: Any) -> str:
        word = m.group(0)
        low = word.lower()
        if len(low) < 5 or not low.isalpha() or low in STOPWORDS or low in vocab:
            return word
        cands = [w for w in vocab_alpha if abs(len(w) - len(low)) <= 2]
        matches = difflib.get_close_matches(low, cands, n=1, cutoff=0.82)
        if not matches:
            return word
        corr = matches[0]
        if word.istitle():
            return corr.capitalize()
        if word.isupper():
            return corr.upper()
        return corr

    return _re.sub(r"\b[A-Za-z]{5,}\b", _replace_tok, question)


# Singleton instances
_lexical_retriever_instance: Optional[LexicalRetriever] = None
_pg_fts_retriever_instance: Optional[PostgresFTSRetriever] = None
_lexical_override_set: bool = False


def get_lexical_retriever(backend: Optional[str] = None) -> LexicalRetriever:
    """
    Return lexical retriever (respects explicit test override first, otherwise
    supports 'pg_fts' on PostgreSQL with SQLite fallback or 'bm25').
    """
    global _lexical_retriever_instance, _pg_fts_retriever_instance
    if _lexical_override_set and _lexical_retriever_instance is not None:
        return _lexical_retriever_instance

    if backend == "bm25":
        if _lexical_retriever_instance is None:
            _lexical_retriever_instance = BM25Retriever(cache_capacity=8)
        return _lexical_retriever_instance

    if backend == "pg_fts":
        if _lexical_retriever_instance is None:
            _lexical_retriever_instance = BM25Retriever(cache_capacity=8)
        if _pg_fts_retriever_instance is None:
            bm25_inst = _lexical_retriever_instance if isinstance(_lexical_retriever_instance, BM25Retriever) else None
            _pg_fts_retriever_instance = PostgresFTSRetriever(fallback_bm25=bm25_inst)
        return _pg_fts_retriever_instance

    if _lexical_retriever_instance is None:
        _lexical_retriever_instance = BM25Retriever(cache_capacity=8)
    return _lexical_retriever_instance


def set_lexical_retriever(retriever: Optional[LexicalRetriever]) -> None:
    """Override the global lexical retriever (pass None to clear test override)."""
    global _lexical_retriever_instance, _lexical_override_set
    _lexical_retriever_instance = retriever
    _lexical_override_set = retriever is not None
