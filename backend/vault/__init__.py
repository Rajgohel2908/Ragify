"""
backend/vault — Encrypted credentials vault for Ragify connectors.
Provides envelope encryption with AES-256-GCM, AAD verification, and master key rotation.
"""
from .keys import (
    VaultError,
    VaultDecryptionError,
    MasterKeyRing,
    get_or_create_tenant_data_key,
    encrypt_secret,
    decrypt_secret,
    rotate_tenant_keys,
    redact_sensitive_text,
)

__all__ = [
    "VaultError",
    "VaultDecryptionError",
    "MasterKeyRing",
    "get_or_create_tenant_data_key",
    "encrypt_secret",
    "decrypt_secret",
    "rotate_tenant_keys",
    "redact_sensitive_text",
]
