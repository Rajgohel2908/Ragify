"""
config.py — Configuration for Ragify Platform.

Reads configuration values from environment variables or .env file with safe defaults.
Supports split deployment (Vercel frontend + Render backend + Supabase PostgreSQL).
"""

import os
import threading
from pathlib import Path
from typing import List, Optional
from env_loading import load_app_dotenv

# backend/.env, else the nearest parent .env; never under pytest (see env_loading.py)
load_app_dotenv()


def _env_bool(name: str, default: bool = False, legacy_name: Optional[str] = None) -> bool:
    raw = os.getenv(name)
    if raw is None and legacy_name:
        raw = os.getenv(legacy_name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_str(name: str, default: str = "", legacy_name: Optional[str] = None) -> str:
    raw = os.getenv(name)
    if raw is None and legacy_name:
        raw = os.getenv(legacy_name)
    return default if raw is None else raw


def _env_int(name: str, default: int, legacy_name: Optional[str] = None) -> int:
    raw = os.getenv(name)
    if raw is None and legacy_name:
        raw = os.getenv(legacy_name)
    return int(raw) if raw is not None else default


# Environment mode
ENV: str = os.getenv("ENV", "development").strip().lower()
IS_PRODUCTION: bool = ENV in ("prod", "production")
IS_RENDER: bool = bool(os.getenv("RENDER", "").strip())


# CORS configuration (comma-separated origins, no trailing slashes, never '*' with credentials)
def _parse_cors_origins() -> List[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return [] if IS_PRODUCTION else ["http://localhost:3000", "http://127.0.0.1:3000"]
    origins: List[str] = []
    for item in raw.split(","):
        cleaned = item.strip().rstrip("/")
        if not cleaned or cleaned == "*":
            continue
        origins.append(cleaned)
    return origins


CORS_ORIGINS: List[str] = _parse_cors_origins()

# Support offline mode through .env once models are cached
if os.getenv("HF_HUB_OFFLINE", "0").strip().lower() in ("1", "true", "yes"):
    os.environ["HF_HUB_OFFLINE"] = "1"
if os.getenv("TRANSFORMERS_OFFLINE", "0").strip().lower() in ("1", "true", "yes"):
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

# Embedding & Reranking configuration
# On Render 512MB free tier, use EMBED_PROVIDER=fastembed (ONNX Runtime, ~120-180MB RAM, zero Gemini quota)
# and ENABLE_LOCAL_RERANKER=0 / WARMUP_MODELS=0 to prevent OOM.
EMBED_PROVIDER: str = os.getenv(
    "EMBED_PROVIDER",
    "fastembed" if (IS_PRODUCTION or IS_RENDER) else "local",
).strip().lower()  # fastembed | local
EMBED_MODEL: str = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
# Phase V6: auto-select multilingual-e5-small for sources with detected Hindi/Hinglish text
EMBED_AUTO_MULTILINGUAL: bool = _env_bool("EMBED_AUTO_MULTILINGUAL", default=True)
EMBED_MULTILINGUAL_MODEL: str = os.getenv("EMBED_MULTILINGUAL_MODEL", "intfloat/multilingual-e5-small").strip()
# Column dimension fixed in chunks schema migration (384 for all-MiniLM-L6-v2)
EMBED_DIM_COLUMN: int = 384
EMBED_QUERY_PREFIX: str = os.getenv("EMBED_QUERY_PREFIX", "")
EMBED_PASSAGE_PREFIX: str = os.getenv("EMBED_PASSAGE_PREFIX", "")

# Phase H7: Filtered vector search & PostgreSQL lexical index
HNSW_ITERATIVE_SCAN: str = os.getenv("HNSW_ITERATIVE_SCAN", "relaxed_order").strip().lower()
HNSW_EF_SEARCH: int = int(os.getenv("HNSW_EF_SEARCH", "200"))
LEXICAL_BACKEND: str = os.getenv("LEXICAL_BACKEND", "pg_fts").strip().lower()  # pg_fts | bm25
ENABLE_LOCAL_RERANKER: bool = _env_bool("ENABLE_LOCAL_RERANKER", default=not (IS_PRODUCTION or IS_RENDER))
WARMUP_MODELS: bool = _env_bool("WARMUP_MODELS", default=not (IS_PRODUCTION or IS_RENDER))

# OCR configuration: auto (gemini if GEMINI_API_KEY set, else tesseract) | gemini | tesseract | none
OCR_PROVIDER: str = os.getenv("OCR_PROVIDER", "auto").strip().lower()
GEMINI_OCR_MODEL: str = os.getenv("GEMINI_OCR_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_OCR_MAX_CONCURRENCY: int = max(1, int(os.getenv("GEMINI_OCR_MAX_CONCURRENCY", "1")))
GEMINI_OCR_MAX_RETRIES: int = max(0, int(os.getenv("GEMINI_OCR_MAX_RETRIES", "3")))
GEMINI_OCR_TIMEOUT: int = max(5, int(os.getenv("GEMINI_OCR_TIMEOUT", "30")))

# Chunking defaults
CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "120"))
CHUNKER_VERSION: str = os.getenv("CHUNKER_VERSION", "chunker-v2-tok").strip()
CHUNK_MAX_TOKENS: int = int(os.getenv("CHUNK_MAX_TOKENS", "200"))
CHUNK_OVERLAP_TOKENS: int = int(os.getenv("CHUNK_OVERLAP_TOKENS", "30"))
EMBED_MAX_TOKENS: int = int(os.getenv("EMBED_MAX_TOKENS", "256"))

# Phase H3: Context Assembly, Neighbors, Provenance & Ordering
NEIGHBOR_MODE: str = os.getenv("NEIGHBOR_MODE", "section_aware").strip().lower()
CONTEXT_TOKEN_BUDGET: int = int(os.getenv("CONTEXT_TOKEN_BUDGET", "2800"))
LOST_IN_MIDDLE_REORDER: bool = _env_bool("LOST_IN_MIDDLE_REORDER", default=True)
PROVENANCE_GATE_WEIGHTING: bool = _env_bool("PROVENANCE_GATE_WEIGHTING", default=True)
LOW_TRUST_ORIGIN_WEIGHT: float = float(os.getenv("LOW_TRUST_ORIGIN_WEIGHT", "0.85"))

# Phase H4: Semantic Cache Safety & Entity/Scope Guard
CACHE_MODE: str = os.getenv("CACHE_MODE", "hardened").strip().lower()
SEMANTIC_CACHE_THRESHOLD: float = float(os.getenv("SEMANTIC_CACHE_THRESHOLD", "0.88"))
CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "86400"))
CACHE_EXACT_MATCH_FIRST: bool = _env_bool("CACHE_EXACT_MATCH_FIRST", default=True)
CACHE_ENTITY_GUARD: bool = _env_bool("CACHE_ENTITY_GUARD", default=True)
CACHE_BYPASS_EXACT_ROUTE: bool = _env_bool("CACHE_BYPASS_EXACT_ROUTE", default=True)
CACHE_BYPASS_IDENTIFIER_QUERIES: bool = _env_bool("CACHE_BYPASS_IDENTIFIER_QUERIES", default=True)

# Retrieval defaults
TOP_K: int = int(os.getenv("TOP_K", "5"))
MIN_SCORE: float = float(os.getenv("MIN_SCORE", "0.30"))

# Phase 5 Retrieval & Reranking configuration (updated in Phase H2 from benchmark h2_calibration_report.json)
RERANK_MODEL: str = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
CANDIDATES_N: int = int(os.getenv("CANDIDATES_N", "30"))
RRF_K: int = int(os.getenv("RRF_K", "60"))
RERANK_TOP_N: int = int(os.getenv("RERANK_TOP_N", "30"))
MIN_BM25: float = float(os.getenv("MIN_BM25", "0.5"))
MIN_RERANK: float = float(os.getenv("MIN_RERANK", "0.05"))
RERANK_ALL_ROUTES: bool = _env_bool("RERANK_ALL_ROUTES", default=True)
GATE_MODE: str = os.getenv("GATE_MODE", "calibrated").strip().lower()
GATE_RERANK_FAIL_THRESHOLD: float = float(os.getenv("GATE_RERANK_FAIL_THRESHOLD", "0.05"))
GATE_RERANK_WEAK_THRESHOLD: float = float(os.getenv("GATE_RERANK_WEAK_THRESHOLD", "0.50"))
GATE_HIGH_RERANK_OVERRIDE: float = float(os.getenv("GATE_HIGH_RERANK_OVERRIDE", "0.70"))
GATE_COVERAGE_FAIL_THRESHOLD: float = float(os.getenv("GATE_COVERAGE_FAIL_THRESHOLD", "0.25"))
GATE_COVERAGE_WEAK_THRESHOLD: float = float(os.getenv("GATE_COVERAGE_WEAK_THRESHOLD", "0.50"))
GATE_DENSE_FAIL_THRESHOLD: float = float(os.getenv("GATE_DENSE_FAIL_THRESHOLD", "0.20"))
GATE_DENSE_WEAK_THRESHOLD: float = float(os.getenv("GATE_DENSE_WEAK_THRESHOLD", "0.35"))
GATE_MARGIN_WEAK_THRESHOLD: float = float(os.getenv("GATE_MARGIN_WEAK_THRESHOLD", "0.02"))

# LLM generation configuration
# LLM generation configuration
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
# GEMINI_MODEL must come from env, no hardcoded model name in generation code
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
LLM_TIMEOUT: int = int(os.getenv("LLM_TIMEOUT", "30"))
LLM_TEMPERATURE: float = max(0.0, min(0.2, float(os.getenv("LLM_TEMPERATURE", "0.1"))))
LLM_CIRCUIT_FAILURE_THRESHOLD: int = max(1, _env_int("LLM_CIRCUIT_FAILURE_THRESHOLD", 3))
LLM_CIRCUIT_COOLDOWN_SECONDS: float = max(1.0, float(os.getenv("LLM_CIRCUIT_COOLDOWN_SECONDS", "60.0")))

# Phase H5: Generation Prompt Hardening & Layered Verification
VERIFIER_MODE: str = os.getenv("VERIFIER_MODE", "hardened").strip().lower()
VERIFIER_STRUCTURED_JSON: bool = _env_bool("VERIFIER_STRUCTURED_JSON", default=True)
VERIFIER_MAX_REGENERATIONS: int = max(0, int(os.getenv("VERIFIER_MAX_REGENERATIONS", "1")))
VERIFIER_STRICT_WEAK_EVIDENCE: bool = _env_bool("VERIFIER_STRICT_WEAK_EVIDENCE", default=True)
VERIFIER_ENTAILMENT_MODE: str = os.getenv("VERIFIER_ENTAILMENT_MODE", "deterministic_polarity").strip().lower()
VERIFIER_NLI_MODEL: str = os.getenv("VERIFIER_NLI_MODEL", "cross-encoder/nli-deberta-v3-small").strip()
VERIFIER_ENABLE_LOCAL_NLI: bool = _env_bool("VERIFIER_ENABLE_LOCAL_NLI", default=not (IS_PRODUCTION or IS_RENDER))
VERIFIER_NLI_ENTAILMENT_THRESHOLD: float = float(os.getenv("VERIFIER_NLI_ENTAILMENT_THRESHOLD", "0.45"))
VERIFIER_NLI_CONTRADICTION_THRESHOLD: float = float(os.getenv("VERIFIER_NLI_CONTRADICTION_THRESHOLD", "0.50"))
INGEST_QUARANTINE_INJECTIONS: bool = _env_bool("INGEST_QUARANTINE_INJECTIONS", default=True)

# Phase H1: Conversation-aware query condensation
CONDENSE_ENABLED: bool = _env_bool("CONDENSE_ENABLED", default=True)
CONDENSE_MODEL: Optional[str] = os.getenv("CONDENSE_MODEL", "").strip() or None
CONDENSE_MAX_HISTORY_TURNS: int = _env_int("CONDENSE_MAX_HISTORY_TURNS", 4)
CONDENSE_RULE_SKIP_ENABLED: bool = _env_bool("CONDENSE_RULE_SKIP_ENABLED", default=True)

# Phase H6: Router v2/v3, Structured Safety, Multi-Part Decomposition & Escalation
ROUTER_RULES_VERSION: str = os.getenv("ROUTER_RULES_VERSION", "router-rules-v2").strip()
ROUTER_MAPPING_CONFIDENCE_THRESHOLD: float = float(os.getenv("ROUTER_MAPPING_CONFIDENCE_THRESHOLD", "0.75"))
MULTIPART_DECOMPOSE_ENABLED: bool = _env_bool("MULTIPART_DECOMPOSE_ENABLED", default=True)
MULTIPART_MAX_SUBQUERIES: int = max(1, int(os.getenv("MULTIPART_MAX_SUBQUERIES", "4")))
DECOMPOSE_MODEL: Optional[str] = os.getenv("DECOMPOSE_MODEL", "").strip() or None
DECOMPOSE_RULE_SKIP_ENABLED: bool = _env_bool("DECOMPOSE_RULE_SKIP_ENABLED", default=True)
ROUTE_ESCALATION_ENABLED: bool = _env_bool("ROUTE_ESCALATION_ENABLED", default=True)

# Stage 3: LLM Tier Guard & Public Chat Priors
LLM_TIER: str = os.getenv("LLM_TIER", "unpaid").lower()  # paid | unpaid
FREE_TIER_MODEL: str = os.getenv("FREE_TIER_MODEL", "gemini-3.5-flash-lite")
RAGIFY_CHAT_SESSION_LIFETIME_SECS: int = _env_int("RAGIFY_CHAT_SESSION_LIFETIME_SECS", 3600, "LOCUS_CHAT_SESSION_LIFETIME_SECS")
RAGIFY_DEFAULT_RPM: int = _env_int("RAGIFY_DEFAULT_RPM", 60, "LOCUS_DEFAULT_RPM")
RAGIFY_DEFAULT_RPD: int = _env_int("RAGIFY_DEFAULT_RPD", 1000, "LOCUS_DEFAULT_RPD")
RAGIFY_HOSTED_RPM: int = _env_int("RAGIFY_HOSTED_RPM", 15, "LOCUS_HOSTED_RPM")
MAX_DOCUMENTS_DEFAULT: int = _env_int("MAX_DOCUMENTS_DEFAULT", 3)

# Stage 1: Authentication & Security Priors
# Argon2id password hashing parameters (RFC 9106 recommended)
RAGIFY_ARGON2_TIME_COST: int = _env_int("RAGIFY_ARGON2_TIME_COST", 3, "LOCUS_ARGON2_TIME_COST")
RAGIFY_ARGON2_MEMORY_COST: int = _env_int("RAGIFY_ARGON2_MEMORY_COST", 65536, "LOCUS_ARGON2_MEMORY_COST")
RAGIFY_ARGON2_PARALLELISM: int = _env_int("RAGIFY_ARGON2_PARALLELISM", 4, "LOCUS_ARGON2_PARALLELISM")
RAGIFY_PASSWORD_MIN_LENGTH: int = _env_int("RAGIFY_PASSWORD_MIN_LENGTH", 10, "LOCUS_PASSWORD_MIN_LENGTH")
RAGIFY_PASSWORD_MAX_LENGTH: int = _env_int("RAGIFY_PASSWORD_MAX_LENGTH", 128, "LOCUS_PASSWORD_MAX_LENGTH")
RAGIFY_ZXCVBN_MIN_SCORE: int = _env_int("RAGIFY_ZXCVBN_MIN_SCORE", 3, "LOCUS_ZXCVBN_MIN_SCORE")

# Session & Cookie configuration
RAGIFY_SESSION_COOKIE_NAME: str = _env_str("RAGIFY_SESSION_COOKIE_NAME", "ragify_session", "LOCUS_SESSION_COOKIE_NAME")
RAGIFY_CSRF_COOKIE_NAME: str = _env_str("RAGIFY_CSRF_COOKIE_NAME", "ragify_csrf", "LOCUS_CSRF_COOKIE_NAME")
RAGIFY_SESSION_IDLE_TIMEOUT_SECS: int = _env_int("RAGIFY_SESSION_IDLE_TIMEOUT_SECS", 604800, "LOCUS_SESSION_IDLE_TIMEOUT_SECS")
RAGIFY_SESSION_ABSOLUTE_LIFETIME_SECS: int = _env_int("RAGIFY_SESSION_ABSOLUTE_LIFETIME_SECS", 2592000, "LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS")
RAGIFY_SESSION_TOUCH_INTERVAL_SECS: int = _env_int("RAGIFY_SESSION_TOUCH_INTERVAL_SECS", 60, "LOCUS_SESSION_TOUCH_INTERVAL_SECS")

# Environment-driven cookie security flags for cross-origin (Vercel -> Render) or shared-domain deploys
RAGIFY_COOKIE_SAMESITE: str = _env_str(
    "RAGIFY_COOKIE_SAMESITE",
    "none" if IS_PRODUCTION else "lax",
).strip().lower()
RAGIFY_COOKIE_SECURE: bool = (
    _env_bool("RAGIFY_COOKIE_SECURE", default=IS_PRODUCTION, legacy_name="LOCUS_COOKIE_SECURE")
    or RAGIFY_COOKIE_SAMESITE == "none"
)
RAGIFY_COOKIE_DOMAIN: Optional[str] = _env_str("RAGIFY_COOKIE_DOMAIN", "").strip() or None

# Account lockout & Brute-force protection
RAGIFY_MAX_FAILED_LOGIN_ATTEMPTS: int = _env_int("RAGIFY_MAX_FAILED_LOGIN_ATTEMPTS", 5, "LOCUS_MAX_FAILED_LOGIN_ATTEMPTS")
RAGIFY_ACCOUNT_LOCKOUT_BASE_SECS: int = _env_int("RAGIFY_ACCOUNT_LOCKOUT_BASE_SECS", 300, "LOCUS_ACCOUNT_LOCKOUT_BASE_SECS")

# Mailer configuration
RAGIFY_MAILER_BACKEND: str = _env_str("RAGIFY_MAILER_BACKEND", "console", "LOCUS_MAILER_BACKEND")
RAGIFY_SMTP_HOST: str = _env_str("RAGIFY_SMTP_HOST", "", "LOCUS_SMTP_HOST")
RAGIFY_SMTP_PORT: int = _env_int("RAGIFY_SMTP_PORT", 587, "LOCUS_SMTP_PORT")
RAGIFY_SMTP_USER: str = _env_str("RAGIFY_SMTP_USER", "", "LOCUS_SMTP_USER")
RAGIFY_SMTP_PASSWORD: str = _env_str("RAGIFY_SMTP_PASSWORD", "", "LOCUS_SMTP_PASSWORD")
RAGIFY_SMTP_FROM: str = _env_str("RAGIFY_SMTP_FROM", "noreply@ragify.local", "LOCUS_SMTP_FROM")

# MFA TOTP secret encryption key (AES-GCM / Fernet)
RAGIFY_MFA_ENCRYPTION_KEY: str = _env_str("RAGIFY_MFA_ENCRYPTION_KEY", "ragify_mfa_key_change_in_prod_32b!", "LOCUS_MFA_ENCRYPTION_KEY")

# Supabase Storage configuration (optional; falls back to local UPLOAD_DIR when unset)
SUPABASE_URL: str = _env_str("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SECRET_KEY: str = _env_str(
    "SUPABASE_SECRET_KEY",
    "",
    legacy_name="SUPABASE_SERVICE_ROLE_KEY",
).strip()
SUPABASE_BUCKET: str = _env_str("SUPABASE_BUCKET", "ragify").strip()

# Backward-compatible aliases (deprecated; use RAGIFY_* names)
LOCUS_CHAT_SESSION_LIFETIME_SECS = RAGIFY_CHAT_SESSION_LIFETIME_SECS
LOCUS_DEFAULT_RPM = RAGIFY_DEFAULT_RPM
LOCUS_DEFAULT_RPD = RAGIFY_DEFAULT_RPD
LOCUS_HOSTED_RPM = RAGIFY_HOSTED_RPM
LOCUS_ARGON2_TIME_COST = RAGIFY_ARGON2_TIME_COST
LOCUS_ARGON2_MEMORY_COST = RAGIFY_ARGON2_MEMORY_COST
LOCUS_ARGON2_PARALLELISM = RAGIFY_ARGON2_PARALLELISM
LOCUS_PASSWORD_MIN_LENGTH = RAGIFY_PASSWORD_MIN_LENGTH
LOCUS_PASSWORD_MAX_LENGTH = RAGIFY_PASSWORD_MAX_LENGTH
LOCUS_ZXCVBN_MIN_SCORE = RAGIFY_ZXCVBN_MIN_SCORE
LOCUS_SESSION_COOKIE_NAME = RAGIFY_SESSION_COOKIE_NAME
LOCUS_CSRF_COOKIE_NAME = RAGIFY_CSRF_COOKIE_NAME
LOCUS_SESSION_IDLE_TIMEOUT_SECS = RAGIFY_SESSION_IDLE_TIMEOUT_SECS
LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS = RAGIFY_SESSION_ABSOLUTE_LIFETIME_SECS
LOCUS_SESSION_TOUCH_INTERVAL_SECS = RAGIFY_SESSION_TOUCH_INTERVAL_SECS
LOCUS_COOKIE_SECURE = RAGIFY_COOKIE_SECURE
LOCUS_MAX_FAILED_LOGIN_ATTEMPTS = RAGIFY_MAX_FAILED_LOGIN_ATTEMPTS
LOCUS_ACCOUNT_LOCKOUT_BASE_SECS = RAGIFY_ACCOUNT_LOCKOUT_BASE_SECS
LOCUS_MAILER_BACKEND = RAGIFY_MAILER_BACKEND
LOCUS_SMTP_HOST = RAGIFY_SMTP_HOST
LOCUS_SMTP_PORT = RAGIFY_SMTP_PORT
LOCUS_SMTP_USER = RAGIFY_SMTP_USER
LOCUS_SMTP_PASSWORD = RAGIFY_SMTP_PASSWORD
LOCUS_SMTP_FROM = RAGIFY_SMTP_FROM
LOCUS_MFA_ENCRYPTION_KEY = RAGIFY_MFA_ENCRYPTION_KEY


def validate_embed_dim(actual_dim: int) -> None:
    """
    Validate that the embedding model dimension matches the database column dimension.
    Fails fast with a clear explanation if there is a mismatch.
    """
    if actual_dim != EMBED_DIM_COLUMN:
        raise ValueError(
            f"Embedding model dimension {actual_dim} does not match the chunks.embedding "
            f"column dimension ({EMBED_DIM_COLUMN}). A new database migration is required "
            f"to alter the chunks.embedding column dimension."
        )
