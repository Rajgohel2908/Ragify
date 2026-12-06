"""
backend/auth/mfa.py — Multi-Factor Authentication via TOTP and recovery codes.

Uses pyotp for RFC 6238 time-based one-time passwords.
Encrypts secrets at rest using Fernet symmetric encryption.
Generates one-time recovery codes stored as SHA-256 hashes.
"""

import base64
import binascii
from functools import lru_cache
import hashlib
import secrets
from typing import List, Tuple
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import pyotp

import config


@lru_cache(maxsize=4)
def _derive_fernet_cipher(raw_key_str: str) -> Fernet:
    raw_key = raw_key_str.encode("utf-8")
    salt = b"locus_mfa_fixed_salt_v1"
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100000,
    )
    derived = base64.urlsafe_b64encode(kdf.derive(raw_key))
    return Fernet(derived)


def _get_fernet_cipher() -> Fernet:
    """Return cached 32-byte Fernet cipher derived from RAGIFY_MFA_ENCRYPTION_KEY."""
    return _derive_fernet_cipher(config.RAGIFY_MFA_ENCRYPTION_KEY)


def encrypt_mfa_secret(secret_plaintext: str) -> str:
    """Encrypt a TOTP secret string."""
    cipher = _get_fernet_cipher()
    return cipher.encrypt(secret_plaintext.encode("utf-8")).decode("utf-8")


def decrypt_mfa_secret(secret_ciphertext: str) -> str:
    """Decrypt a TOTP secret string."""
    cipher = _get_fernet_cipher()
    return cipher.decrypt(secret_ciphertext.encode("utf-8")).decode("utf-8")


def generate_totp_setup(email: str, issuer: str = "Ragify") -> Tuple[str, str]:
    """
    Generate a new TOTP base32 secret and provisioning URI.
    Returns: (secret, provisioning_uri)
    """
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    provisioning_uri = totp.provisioning_uri(name=email, issuer_name=issuer)
    return secret, provisioning_uri


def generate_recovery_codes(count: int = 10) -> Tuple[List[str], List[str]]:
    """
    Generate recovery codes.
    Returns: (plain_recovery_codes, hashed_recovery_codes)
    """
    plain_codes = []
    hashed_codes = []
    for _ in range(count):
        code = secrets.token_hex(4).upper()  # 8 characters, e.g. "A1B2C3D4"
        h = hashlib.sha256(code.encode("utf-8")).hexdigest()
        plain_codes.append(code)
        hashed_codes.append(h)
    return plain_codes, hashed_codes


def verify_totp(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with a ±1 window (allow 30s clock drift)."""
    if not code or not secret:
        return False
    try:
        totp = pyotp.TOTP(secret.strip())
        return bool(totp.verify(code.strip(), valid_window=1))
    except (binascii.Error, ValueError):
        return False
