"""
retrieval/infra.py — Infrastructure & Embedding Configuration (Phase H7).

Centralizes versioned settings for:
1. Filtered HNSW vector search (`iterative_scan`, `hnsw_ef_search`).
2. Lexical index backend (`pg_fts` vs `bm25`).
3. Embedding model selection (`embed_model`, `embed_dim`, `embed_max_tokens`,
   `query_prefix`, `passage_prefix`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import config


EMBEDDING_PRESETS: Dict[str, Dict[str, Any]] = {
    "sentence-transformers/all-MiniLM-L6-v2": {
        "dim": 384,
        "max_tokens": 256,
        "query_prefix": "",
        "passage_prefix": "",
        "language": "en",
    },
    "intfloat/multilingual-e5-small": {
        "dim": 384,
        "max_tokens": 512,
        "query_prefix": "query: ",
        "passage_prefix": "passage: ",
        "language": "multilingual",
    },
    "intfloat/multilingual-e5-base": {
        "dim": 768,
        "max_tokens": 512,
        "query_prefix": "query: ",
        "passage_prefix": "passage: ",
        "language": "multilingual",
    },
    "BAAI/bge-small-en-v1.5": {
        "dim": 384,
        "max_tokens": 512,
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "passage_prefix": "",
        "language": "en",
    },
    "BAAI/bge-base-en-v1.5": {
        "dim": 768,
        "max_tokens": 512,
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "passage_prefix": "",
        "language": "en",
    },
    "BAAI/bge-m3": {
        "dim": 1024,
        "max_tokens": 8192,
        "query_prefix": "",
        "passage_prefix": "",
        "language": "multilingual",
    },
}


def infer_embedder_spec(model_name: Optional[str]) -> Dict[str, Any]:
    """Return dim, max_tokens, and prefix conventions for a configured model."""
    name = (model_name or getattr(config, "EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")).strip()
    if name in EMBEDDING_PRESETS:
        return dict(EMBEDDING_PRESETS[name])
    lower = name.lower()
    if "bge-m3" in lower:
        return {"dim": 1024, "max_tokens": 8192, "query_prefix": "", "passage_prefix": "", "language": "multilingual"}
    if "multilingual-e5-small" in lower:
        return {"dim": 384, "max_tokens": 512, "query_prefix": "query: ", "passage_prefix": "passage: ", "language": "multilingual"}
    if "multilingual-e5" in lower or "e5-base" in lower or "e5-large" in lower:
        dim = 1024 if "large" in lower else 768
        return {"dim": dim, "max_tokens": 512, "query_prefix": "query: ", "passage_prefix": "passage: ", "language": "multilingual"}
    if "bge-small" in lower:
        return {"dim": 384, "max_tokens": 512, "query_prefix": "Represent this sentence for searching relevant passages: ", "passage_prefix": "", "language": "en"}
    if "bge-base" in lower:
        return {"dim": 768, "max_tokens": 512, "query_prefix": "Represent this sentence for searching relevant passages: ", "passage_prefix": "", "language": "en"}
    if "bge-large" in lower:
        return {"dim": 1024, "max_tokens": 512, "query_prefix": "Represent this sentence for searching relevant passages: ", "passage_prefix": "", "language": "en"}
    if "mpnet" in lower:
        return {"dim": 768, "max_tokens": 512, "query_prefix": "", "passage_prefix": "", "language": "en"}
    return {
        "dim": int(getattr(config, "EMBED_DIM_COLUMN", 384) or 384),
        "max_tokens": int(getattr(config, "EMBED_MAX_TOKENS", 256) or 256),
        "query_prefix": str(getattr(config, "EMBED_QUERY_PREFIX", "") or ""),
        "passage_prefix": str(getattr(config, "EMBED_PASSAGE_PREFIX", "") or ""),
        "language": "en",
    }


@dataclass
class InfraConfig:
    """Versioned infrastructure & embedding configuration for A/B comparison."""

    iterative_scan: str = getattr(config, "HNSW_ITERATIVE_SCAN", "relaxed_order")
    hnsw_ef_search: int = int(getattr(config, "HNSW_EF_SEARCH", 200))
    lexical_backend: str = getattr(config, "LEXICAL_BACKEND", "pg_fts")
    embed_model: str = getattr(config, "EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    embed_dim: int = int(getattr(config, "EMBED_DIM_COLUMN", 384))
    embed_max_tokens: int = int(getattr(config, "EMBED_MAX_TOKENS", 256))
    query_prefix: str = getattr(config, "EMBED_QUERY_PREFIX", "")
    passage_prefix: str = getattr(config, "EMBED_PASSAGE_PREFIX", "")
    version: str = "infra-v2"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "iterative_scan": self.iterative_scan,
            "hnsw_ef_search": self.hnsw_ef_search,
            "lexical_backend": self.lexical_backend,
            "embed_model": self.embed_model,
            "embed_dim": self.embed_dim,
            "embed_max_tokens": self.embed_max_tokens,
            "query_prefix": self.query_prefix,
            "passage_prefix": self.passage_prefix,
            "version": self.version,
        }


def resolve_infra_config(
    pipeline_cfg: Optional[Any] = None,
    variant: Optional[Dict[str, Any]] = None,
    explicit: Optional[InfraConfig] = None,
) -> InfraConfig:
    """Resolve InfraConfig from explicit override > variant > PipelineConfig > config defaults."""
    if explicit is not None:
        return explicit

    raw: Dict[str, Any] = {}
    is_baseline = False
    if pipeline_cfg is not None:
        kind = (getattr(pipeline_cfg, "kind", "") or "").lower()
        spec = getattr(pipeline_cfg, "spec", None) or {}
        if isinstance(spec, dict):
            if isinstance(spec.get("infra"), dict):
                raw.update(spec["infra"])
            for k in (
                "iterative_scan",
                "hnsw_ef_search",
                "lexical_backend",
                "embed_model",
                "embed_dim",
                "embed_max_tokens",
                "query_prefix",
                "passage_prefix",
            ):
                if k in spec:
                    raw[k] = spec[k]
        if kind == "baseline" and not raw:
            is_baseline = True

    if isinstance(variant, dict):
        if isinstance(variant.get("infra"), dict):
            raw.update(variant["infra"])
        for k in (
            "iterative_scan",
            "hnsw_ef_search",
            "lexical_backend",
            "embed_model",
            "embed_dim",
            "embed_max_tokens",
            "query_prefix",
            "passage_prefix",
        ):
            if k in variant:
                raw[k] = variant[k]

    if is_baseline:
        return InfraConfig(
            iterative_scan="off",
            hnsw_ef_search=40,
            lexical_backend="bm25",
            embed_model=getattr(config, "EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            embed_dim=int(getattr(config, "EMBED_DIM_COLUMN", 384)),
            embed_max_tokens=int(getattr(config, "EMBED_MAX_TOKENS", 256)),
            query_prefix="",
            passage_prefix="",
            version="infra-v1",
        )

    embed_model = str(raw.get("embed_model") or getattr(config, "EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")).strip()
    inferred = infer_embedder_spec(embed_model)

    iter_scan = str(raw.get("iterative_scan") or getattr(config, "HNSW_ITERATIVE_SCAN", "relaxed_order")).strip().lower()
    if iter_scan not in ("off", "relaxed_order", "strict_order"):
        iter_scan = "relaxed_order"

    ef_search = int(raw.get("hnsw_ef_search") or getattr(config, "HNSW_EF_SEARCH", 200))
    ef_search = max(10, min(1000, ef_search))

    lex_backend = str(raw.get("lexical_backend") or getattr(config, "LEXICAL_BACKEND", "pg_fts")).strip().lower()
    if lex_backend not in ("pg_fts", "bm25"):
        lex_backend = "pg_fts"

    return InfraConfig(
        iterative_scan=iter_scan,
        hnsw_ef_search=ef_search,
        lexical_backend=lex_backend,
        embed_model=embed_model,
        embed_dim=int(raw.get("embed_dim") or inferred["dim"]),
        embed_max_tokens=int(raw.get("embed_max_tokens") or inferred["max_tokens"]),
        query_prefix=str(raw["query_prefix"]) if "query_prefix" in raw else str(inferred["query_prefix"]),
        passage_prefix=str(raw["passage_prefix"]) if "passage_prefix" in raw else str(inferred["passage_prefix"]),
        version=str(raw.get("version") or "infra-v2"),
    )
