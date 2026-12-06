"""
backend/vault/keys.py — Credentials Vault with Envelope Encryption (AES-256-GCM).

Security architecture:
- Master keys configured in environment variable LOCUS_MASTER_KEYS (never stored in DB).
- Per-tenant data key encrypted by master key (stored in tenant_keys).
- Connector secrets encrypted by tenant data key using AES-256-GCM.
- AAD (Additional Authenticated Data) bound to f"{tenant_id}|{connector_id}|{purpose}"
  to prevent ciphertext transfer across tenants or connectors.
- Fresh 96-bit (12-byte) nonce for every encryption.
- Write-only secrets: API returns fingerprint and last4 only.
- Master key rotation via rotate_tenant_keys().
"""

import base64
import binascii
import hashlib
import json
import logging
import os
from typing import Dict, List, Optional, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy.orm import Session

from db import TenantKey

logger = logging.getLogger("locus.vault")

# Default dev master key seed if LOCUS_MASTER_KEYS is not explicitly configured
_DEV_FALLBACK_SEED = b"locus-development-envelope-master-key-seed-2026"


class VaultError(Exception):
    """Base exception for vault operations."""
    pass


class VaultDecryptionError(VaultError):
    """Raised when ciphertext authentication, tag, or AAD validation fails."""
    pass


class MasterKeyRing:
    """
    Manages the active master keys loaded from LOCUS_MASTER_KEYS env var.
    Format supported:
      1. Comma-separated: "mk_2026_01:<b64_or_hex_32bytes>,mk_2025_01:<b64_or_hex_32bytes>"
      2. JSON object: '{"mk_2026_01": "<b64_or_hex>", "mk_2025_01": "<b64_or_hex>"}'
    """

    def __init__(self, raw_config: Optional[str] = None):
        self._keys: Dict[str, bytes] = {}
        self._primary_key_id: Optional[str] = None
        self._load_keys(raw_config or os.getenv("LOCUS_MASTER_KEYS", ""))

    def _parse_key_bytes(self, val: str) -> bytes:
        val = val.strip()
        # Try 64-char hex
        if len(val) == 64:
            try:
                return bytes.fromhex(val)
            except ValueError:
                pass
        # Try base64
        try:
            decoded = base64.b64decode(val)
            if len(decoded) == 32:
                return decoded
        except Exception:
            pass
        # Fallback SHA256 of raw string to guarantee 32-byte key
        return hashlib.sha256(val.encode("utf-8")).digest()

    def _load_keys(self, raw_config: str) -> None:
        raw_config = raw_config.strip()
        if not raw_config:
            import config as app_config
            if app_config.IS_PRODUCTION:
                raise VaultError("LOCUS_MASTER_KEYS must be configured in production (dev fallback seed is forbidden).")
            # Fallback for dev / test environments
            default_key = hashlib.sha256(_DEV_FALLBACK_SEED).digest()
            self._keys["mk_dev_default"] = default_key
            self._primary_key_id = "mk_dev_default"
            return

        # Check JSON
        if raw_config.startswith("{") and raw_config.endswith("}"):
            try:
                data = json.loads(raw_config)
                for kid, kval in data.items():
                    kbytes = self._parse_key_bytes(str(kval))
                    self._keys[kid] = kbytes
                    if self._primary_key_id is None:
                        self._primary_key_id = kid
                if self._primary_key_id:
                    return
            except Exception as e:
                logger.warning("Failed parsing LOCUS_MASTER_KEYS as JSON: %s", e)

        # Comma-separated pairs: "id:key,id:key"
        pairs = [p.strip() for p in raw_config.split(",") if p.strip()]
        for p in pairs:
            if ":" in p:
                kid, kval = p.split(":", 1)
                kid = kid.strip()
                kbytes = self._parse_key_bytes(kval)
                self._keys[kid] = kbytes
                if self._primary_key_id is None:
                    self._primary_key_id = kid
            else:
                # Single raw key without ID
                kbytes = self._parse_key_bytes(p)
                self._keys["mk_primary"] = kbytes
                if self._primary_key_id is None:
                    self._primary_key_id = "mk_primary"

        if not self._keys:
            default_key = hashlib.sha256(_DEV_FALLBACK_SEED).digest()
            self._keys["mk_dev_default"] = default_key
            self._primary_key_id = "mk_dev_default"

    @property
    def primary_key_id(self) -> str:
        if not self._primary_key_id:
            raise VaultError("No master key available in keyring")
        return self._primary_key_id

    def get_key(self, key_id: str) -> bytes:
        if key_id not in self._keys:
            raise VaultError(f"Master key ID '{key_id}' not found in active master key ring")
        return self._keys[key_id]

    def add_key(self, key_id: str, key_bytes: bytes, set_primary: bool = False) -> None:
        if len(key_bytes) != 32:
            raise ValueError("Master key must be exactly 32 bytes (256 bits)")
        self._keys[key_id] = key_bytes
        if set_primary or self._primary_key_id is None:
            self._primary_key_id = key_id

    def list_key_ids(self) -> List[str]:
        return list(self._keys.keys())


# Global singleton instance
_KEYRING: Optional[MasterKeyRing] = None


def get_master_keyring() -> MasterKeyRing:
    global _KEYRING
    if _KEYRING is None:
        _KEYRING = MasterKeyRing()
    return _KEYRING


def set_master_keyring(ring: MasterKeyRing) -> None:
    global _KEYRING
    _KEYRING = ring


# ── Tenant Data Key Lifecycle ──────────────────────────────────────────────────

def _tenant_aad(tenant_id: int) -> bytes:
    return f"tenant_key|{tenant_id}".encode("utf-8")


def get_or_create_tenant_data_key(db: Session, tenant_id: int) -> bytes:
    """
    Retrieve and decrypt the 256-bit data key for a tenant, or generate a fresh
    data key and persist it encrypted with the primary master key.
    """
    ring = get_master_keyring()
    row = db.query(TenantKey).filter(TenantKey.tenant_id == tenant_id).first()

    if row:
        master_key = ring.get_key(row.master_key_id)
        aesgcm = AESGCM(master_key)
        try:
            data_key = aesgcm.decrypt(
                bytes(row.data_key_nonce),
                bytes(row.encrypted_data_key),
                _tenant_aad(tenant_id),
            )
            return data_key
        except InvalidTag:
            raise VaultDecryptionError(
                f"Failed to decrypt tenant data key for tenant {tenant_id}: authentication tag mismatch"
            )

    # Generate a fresh 256-bit (32-byte) data key for this tenant
    data_key = os.urandom(32)
    nonce = os.urandom(12)  # 96-bit standard AES-GCM nonce
    primary_kid = ring.primary_key_id
    master_key = ring.get_key(primary_kid)

    aesgcm = AESGCM(master_key)
    ciphertext = aesgcm.encrypt(nonce, data_key, _tenant_aad(tenant_id))

    from sqlalchemy.exc import IntegrityError
    new_row = TenantKey(
        tenant_id=tenant_id,
        encrypted_data_key=ciphertext,
        data_key_nonce=nonce,
        master_key_id=primary_kid,
    )
    try:
        with db.begin_nested():
            db.add(new_row)
            db.flush()
        return data_key
    except IntegrityError:
        existing = db.query(TenantKey).filter(TenantKey.tenant_id == tenant_id).first()
        if existing:
            master_key = ring.get_key(existing.master_key_id)
            return AESGCM(master_key).decrypt(
                bytes(existing.data_key_nonce),
                bytes(existing.encrypted_data_key),
                _tenant_aad(tenant_id),
            )
        raise


# ── Secret Encryption & Decryption ─────────────────────────────────────────────

def _secret_aad(tenant_id: int, connector_id: int, purpose: str) -> bytes:
    return f"{tenant_id}|{connector_id}|{purpose}".encode("utf-8")


def compute_fingerprint(secret: str) -> str:
    """Compute sha256 fingerprint for secret verification without exposing plaintext."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:16]


def compute_last4(secret: str) -> str:
    """Mask secret, exposing only the last 4 characters when length > 4."""
    if len(secret) <= 4:
        return "****"
    return "..." + secret[-4:]


def encrypt_secret(
    db: Session,
    tenant_id: int,
    connector_id: int,
    purpose: str,
    plaintext: str,
) -> Tuple[bytes, bytes, str, str, str]:
    """
    Encrypt a connector secret with the tenant data key and AAD.
    Returns: (ciphertext, nonce, primary_master_key_id, fingerprint, masked_last4)
    """
    data_key = get_or_create_tenant_data_key(db, tenant_id)
    nonce = os.urandom(12)  # Fresh 96-bit nonce
    aad = _secret_aad(tenant_id, connector_id, purpose)

    aesgcm = AESGCM(data_key)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)

    ring = get_master_keyring()
    fingerprint = compute_fingerprint(plaintext)
    last4 = compute_last4(plaintext)

    return ciphertext, nonce, ring.primary_key_id, fingerprint, last4


def decrypt_secret(
    db: Session,
    tenant_id: int,
    connector_id: int,
    purpose: str,
    ciphertext: bytes,
    nonce: bytes,
) -> str:
    """
    Decrypt a connector secret. Verifies that the tenant_id, connector_id,
    and purpose match the AAD used during encryption.
    """
    data_key = get_or_create_tenant_data_key(db, tenant_id)
    aad = _secret_aad(tenant_id, connector_id, purpose)

    aesgcm = AESGCM(data_key)
    try:
        plain_bytes = aesgcm.decrypt(bytes(nonce), bytes(ciphertext), aad)
        return plain_bytes.decode("utf-8")
    except InvalidTag:
        raise VaultDecryptionError(
            f"Vault decryption failed for connector {connector_id} on tenant {tenant_id}. "
            "Invalid tag or AAD mismatch (secret cannot be transferred across tenants or connectors)."
        )


# ── Key Rotation ───────────────────────────────────────────────────────────────

def rotate_tenant_keys(db: Session, new_master_key_id: str) -> int:
    """
    Re-encrypt all tenant data keys with a new master key ID.
    Because connector secrets are encrypted by the tenant data key, connector
    secret ciphertexts remain untouched and valid across master key rotations!
    Returns number of tenant data keys updated.
    """
    ring = get_master_keyring()
    new_master_key = ring.get_key(new_master_key_id)
    new_aesgcm = AESGCM(new_master_key)

    tenant_keys = db.query(TenantKey).all()
    rotated_count = 0

    for tk in tenant_keys:
        if tk.master_key_id == new_master_key_id:
            continue

        # Decrypt with old master key
        old_master_key = ring.get_key(tk.master_key_id)
        old_aesgcm = AESGCM(old_master_key)
        try:
            data_key = old_aesgcm.decrypt(
                bytes(tk.data_key_nonce),
                bytes(tk.encrypted_data_key),
                _tenant_aad(tk.tenant_id),
            )
        except InvalidTag:
            raise VaultDecryptionError(
                f"Failed to decrypt tenant key {tk.id} during rotation with old key {tk.master_key_id}"
            )

        # Encrypt with new master key and a fresh nonce
        fresh_nonce = os.urandom(12)
        new_ciphertext = new_aesgcm.encrypt(fresh_nonce, data_key, _tenant_aad(tk.tenant_id))

        tk.encrypted_data_key = new_ciphertext
        tk.data_key_nonce = fresh_nonce
        tk.master_key_id = new_master_key_id
        rotated_count += 1

    db.commit()
    logger.info("Rotated %d tenant data keys to master key %s", rotated_count, new_master_key_id)
    return rotated_count


# ── Redaction Helper ───────────────────────────────────────────────────────────

def redact_sensitive_text(text: str, secrets: Optional[List[str]] = None) -> str:
    """
    Redact known plaintext secrets from log messages, traces, and error outputs.
    """
    if not text or not secrets:
        return text
    result = text
    for sec in secrets:
        if sec and len(sec) >= 3 and sec in result:
            result = result.replace(sec, "***REDACTED***")
    return result
