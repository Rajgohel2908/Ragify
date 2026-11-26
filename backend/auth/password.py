"""
backend/auth/password.py — Password hashing, strength validation, and timing protection.

Argon2id (RFC 9106) with parameters defined in config priors.
Dummy verification executes on unknown emails to prevent timing-based user enumeration.
"""

from typing import Optional, Tuple
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
import zxcvbn

import config

# Initialize Argon2id hasher with configured priors
hasher = PasswordHasher(
    time_cost=config.LOCUS_ARGON2_TIME_COST,
    memory_cost=config.LOCUS_ARGON2_MEMORY_COST,
    parallelism=config.LOCUS_ARGON2_PARALLELISM,
    hash_len=32,
    salt_len=16,
)

# Pre-computed dummy hash using the exact same hasher parameters.
# Used for constant-work dummy verification when an email is not found.
DUMMY_HASH = hasher.hash("dummy_constant_work_timing_pad_pass_123")


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> Tuple[bool, bool]:
    """
    Verify password against Argon2id hash.
    Returns (is_valid, needs_rehash).
    """
    try:
        is_valid = hasher.verify(password_hash, password)
        needs_rehash = hasher.check_needs_rehash(password_hash)
        return is_valid, needs_rehash
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False


def verify_dummy(password: str) -> None:
    """
    Execute Argon2id verification against a precomputed dummy hash.
    Ensures CPU/memory execution time is indistinguishable between existing and non-existing accounts.
    """
    try:
        hasher.verify(DUMMY_HASH, password)
    except Exception:
        # Dummy verification will always fail; suppress exception
        pass


def validate_password_strength(password: str, email: str = "") -> Optional[str]:
    """
    Validate password against policy:
    1. Length between LOCUS_PASSWORD_MIN_LENGTH and LOCUS_PASSWORD_MAX_LENGTH.
    2. Must not contain the email or local username part.
    3. zxcvbn score >= LOCUS_ZXCVBN_MIN_SCORE.

    Returns None if valid, or an error message string if invalid.
    """
    if not password:
        return "Password is required."

    if len(password) < config.LOCUS_PASSWORD_MIN_LENGTH:
        return f"Password must be at least {config.LOCUS_PASSWORD_MIN_LENGTH} characters long."

    if len(password) > config.LOCUS_PASSWORD_MAX_LENGTH:
        return f"Password cannot exceed {config.LOCUS_PASSWORD_MAX_LENGTH} characters."

    # Check for email substring in password
    if email:
        clean_email = email.strip().lower()
        clean_pwd = password.lower()
        if clean_email and clean_email in clean_pwd:
            return "Password must not contain your email address."
        local_part = clean_email.split("@")[0] if "@" in clean_email else ""
        if len(local_part) >= 3 and local_part in clean_pwd:
            return "Password must not contain your email username."

    # zxcvbn strength assessment
    user_inputs = []
    if email:
        user_inputs.extend([email, email.split("@")[0]])

    result = zxcvbn.zxcvbn(password, user_inputs=user_inputs)
    score = result.get("score", 0)

    if score < config.LOCUS_ZXCVBN_MIN_SCORE:
        feedback = result.get("feedback", {})
        warning = feedback.get("warning")
        suggestions = feedback.get("suggestions", [])
        detail = warning if warning else "Password is too weak."
        if suggestions:
            detail += f" ({', '.join(suggestions)})"
        return f"Password strength score is {score}/{config.LOCUS_ZXCVBN_MIN_SCORE}. {detail}"

    return None
