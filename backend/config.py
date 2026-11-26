"""
config.py — Configuration for Phase 4 Baseline RAG.

Reads configuration values from environment variables or .env file with safe defaults.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from backend directory if present
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# Support offline mode through .env once models are cached
if os.getenv("HF_HUB_OFFLINE", "0").strip().lower() in ("1", "true", "yes"):
    os.environ["HF_HUB_OFFLINE"] = "1"
if os.getenv("TRANSFORMERS_OFFLINE", "0").strip().lower() in ("1", "true", "yes"):
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

# Embedding configuration
EMBED_MODEL: str = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
# Column dimension fixed in chunks schema migration (384 for all-MiniLM-L6-v2)
EMBED_DIM_COLUMN: int = 384

# Chunking defaults
CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "120"))

# Retrieval defaults
TOP_K: int = int(os.getenv("TOP_K", "5"))
MIN_SCORE: float = float(os.getenv("MIN_SCORE", "0.30"))

# Phase 5 Retrieval & Reranking configuration
RERANK_MODEL: str = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
CANDIDATES_N: int = int(os.getenv("CANDIDATES_N", "20"))
RRF_K: int = int(os.getenv("RRF_K", "60"))
RERANK_TOP_N: int = int(os.getenv("RERANK_TOP_N", "20"))
MIN_BM25: float = float(os.getenv("MIN_BM25", "0.5"))
MIN_RERANK: float = float(os.getenv("MIN_RERANK", "0.50"))

# LLM generation configuration
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
# GEMINI_MODEL must come from env, no hardcoded model name in generation code
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
LLM_TIMEOUT: int = int(os.getenv("LLM_TIMEOUT", "30"))

# Stage 3: LLM Tier Guard & Public Chat Priors
LLM_TIER: str = os.getenv("LLM_TIER", "unpaid").lower()  # paid | unpaid
FREE_TIER_MODEL: str = os.getenv("FREE_TIER_MODEL", "gemini-3.5-flash-lite")
LOCUS_CHAT_SESSION_LIFETIME_SECS: int = int(os.getenv("LOCUS_CHAT_SESSION_LIFETIME_SECS", "3600"))  # 1 hour
LOCUS_DEFAULT_RPM: int = int(os.getenv("LOCUS_DEFAULT_RPM", "60"))
LOCUS_DEFAULT_RPD: int = int(os.getenv("LOCUS_DEFAULT_RPD", "1000"))
LOCUS_HOSTED_RPM: int = int(os.getenv("LOCUS_HOSTED_RPM", "15"))

# Stage 1: Authentication & Security Priors
# Argon2id password hashing parameters (RFC 9106 recommended)
LOCUS_ARGON2_TIME_COST: int = int(os.getenv("LOCUS_ARGON2_TIME_COST", "3"))
LOCUS_ARGON2_MEMORY_COST: int = int(os.getenv("LOCUS_ARGON2_MEMORY_COST", "65536"))  # 64 MiB
LOCUS_ARGON2_PARALLELISM: int = int(os.getenv("LOCUS_ARGON2_PARALLELISM", "4"))
LOCUS_PASSWORD_MIN_LENGTH: int = int(os.getenv("LOCUS_PASSWORD_MIN_LENGTH", "10"))
LOCUS_PASSWORD_MAX_LENGTH: int = int(os.getenv("LOCUS_PASSWORD_MAX_LENGTH", "128"))
LOCUS_ZXCVBN_MIN_SCORE: int = int(os.getenv("LOCUS_ZXCVBN_MIN_SCORE", "3"))

# Session & Cookie configuration
LOCUS_SESSION_COOKIE_NAME: str = os.getenv("LOCUS_SESSION_COOKIE_NAME", "locus_session")
LOCUS_CSRF_COOKIE_NAME: str = os.getenv("LOCUS_CSRF_COOKIE_NAME", "locus_csrf")
LOCUS_SESSION_IDLE_TIMEOUT_SECS: int = int(os.getenv("LOCUS_SESSION_IDLE_TIMEOUT_SECS", "3600"))        # 1 hour
LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS: int = int(os.getenv("LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS", "86400"))  # 24 hours
LOCUS_SESSION_TOUCH_INTERVAL_SECS: int = int(os.getenv("LOCUS_SESSION_TOUCH_INTERVAL_SECS", "60"))     # 60s throttle
LOCUS_COOKIE_SECURE: bool = os.getenv("LOCUS_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")

# Account lockout & Brute-force protection
LOCUS_MAX_FAILED_LOGIN_ATTEMPTS: int = int(os.getenv("LOCUS_MAX_FAILED_LOGIN_ATTEMPTS", "5"))
LOCUS_ACCOUNT_LOCKOUT_BASE_SECS: int = int(os.getenv("LOCUS_ACCOUNT_LOCKOUT_BASE_SECS", "300"))       # 5 minutes base

# Mailer configuration
LOCUS_MAILER_BACKEND: str = os.getenv("LOCUS_MAILER_BACKEND", "console")  # console | smtp
LOCUS_SMTP_HOST: str = os.getenv("LOCUS_SMTP_HOST", "")
LOCUS_SMTP_PORT: int = int(os.getenv("LOCUS_SMTP_PORT", "587"))
LOCUS_SMTP_USER: str = os.getenv("LOCUS_SMTP_USER", "")
LOCUS_SMTP_PASSWORD: str = os.getenv("LOCUS_SMTP_PASSWORD", "")
LOCUS_SMTP_FROM: str = os.getenv("LOCUS_SMTP_FROM", "noreply@locus.local")

# MFA TOTP secret encryption key (AES-GCM / Fernet)
LOCUS_MFA_ENCRYPTION_KEY: str = os.getenv("LOCUS_MFA_ENCRYPTION_KEY", "locus_mfa_key_change_in_prod_32b!")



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
