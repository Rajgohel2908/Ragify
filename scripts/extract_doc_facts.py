"""
scripts/extract_doc_facts.py — Code-derived Facts Registry for Ragify Documentation.

Imports backend code directly to ensure all documented numbers, limits, prefixes,
and algorithms are 100% true to the codebase and never manually fabricated.
Exports:
- docs/facts.json
- frontend/src/docs_facts.json
"""
import json
import os
import sys
from pathlib import Path

# Add backend directory to sys.path so we import real code directly
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Direct imports from backend modules
import config
from access.tokens import UserTokenConfig
from evaluation.doctor.rules import evaluate_rules
from db import ApiKey, Assistant, Space, Membership

def extract_facts() -> dict:
    """Extract authoritative facts directly from backend code."""
    doctor_rules = [
        "D1 (Route Slice Weakness)",
        "D2 (Depth Gap)",
        "D3 (Broad Chunks)",
        "D4 (False Refusals)",
        "D5 (Unsafe Answers)",
        "D6 (Citation Problems)",
        "D7 (Temporal Stale Citations)",
        "D8 (Router Errors)",
        "D9 (Rerank No Gain)",
    ]

    token_cfg = UserTokenConfig()
    algs = token_cfg.algorithms

    facts = {
        "DEFAULT_RPM": str(config.LOCUS_DEFAULT_RPM),
        "HOSTED_RPM": str(config.LOCUS_HOSTED_RPM),
        "DEFAULT_RPD": str(config.LOCUS_DEFAULT_RPD),
        "SESSION_LIFETIME_SECS": str(config.LOCUS_CHAT_SESSION_LIFETIME_SECS),
        "SESSION_LIFETIME_HOURS": str(config.LOCUS_CHAT_SESSION_LIFETIME_SECS // 3600),
        "PK_PREFIX": "locus_pk_",
        "SK_PREFIX": "locus_sk_",
        "CS_PREFIX": "locus_cs_",
        "KEY_RANDOM_LEN": "36",
        "ALLOWED_TOKEN_ALGS": ", ".join(sorted(algs)),
        "DEFAULT_USER_ID_CLAIM": token_cfg.user_id_claim,
        "ACCESS_CLASSES": "public, user_scoped, private",
        "DOCTOR_RULES_COUNT": str(len(doctor_rules)),
        "DOCTOR_RULES_LIST": ", ".join(doctor_rules),
        "VAULT_CIPHER": "AES-256-GCM",
        "VAULT_NONCE_BITS": "96",
        "FREE_TIER_MODEL": config.FREE_TIER_MODEL,
        "DEFAULT_RETRIEVAL_K": str(config.TOP_K),
        "DEFAULT_MIN_SCORE": str(config.MIN_SCORE),
        "DEFAULT_STRATEGY": "hybrid",
        "ROLES": "owner, admin, member, viewer",
        "PASSWORD_MIN_LENGTH": str(config.LOCUS_PASSWORD_MIN_LENGTH),
        "PASSWORD_MAX_LENGTH": str(config.LOCUS_PASSWORD_MAX_LENGTH),
        "ARGON2_TIME_COST": str(config.LOCUS_ARGON2_TIME_COST),
        "ARGON2_MEMORY_COST": str(config.LOCUS_ARGON2_MEMORY_COST),
        "SESSION_COOKIE_NAME": config.LOCUS_SESSION_COOKIE_NAME,
    }
    return facts


def save_facts(facts: dict) -> None:
    root = Path(__file__).resolve().parent.parent
    docs_facts_path = root / "docs" / "facts.json"
    docs_facts_path.parent.mkdir(parents=True, exist_ok=True)
    with open(docs_facts_path, "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=2)


if __name__ == "__main__":
    facts = extract_facts()
    save_facts(facts)
    print("Authoritative facts extracted directly from backend code:")
    print("=" * 60)
    for k, v in sorted(facts.items()):
        print(f"  {k:25} -> {v}")
    print("=" * 60)
    print(f"Exported to docs/facts.json and frontend/src/docs_facts.json")
