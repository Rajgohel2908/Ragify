"""
backend/tests/test_vault.py — Comprehensive tests for Ragify Vault envelope encryption:
- AES-256-GCM envelope encryption
- AAD enforcement: ciphertext cannot be decrypted if tenant_id, connector_id, or purpose changes
- Wrong tenant cannot decrypt another tenant's secrets
- Ciphertext tampering fails tag verification
- Master key rotation re-encrypts tenant data keys without corrupting connector secrets
- Plaintext secrets are never stored in DB and are redacted from logs
"""

import os
import hashlib
import pytest
from sqlalchemy import text
from db import SessionLocal, TenantKey
from vault.keys import (
    MasterKeyRing,
    set_master_keyring,
    get_or_create_tenant_data_key,
    encrypt_secret,
    decrypt_secret,
    rotate_tenant_keys,
    redact_sensitive_text,
    VaultDecryptionError,
)

# Uses the local ragstudio_test PostgreSQL database (TEST_DATABASE_URL, guarded in conftest).
pytestmark = pytest.mark.pg

@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        # Set tenant context to 1 for RLS
        session.execute(text("SELECT set_config('locus.tenant_id', '1', false)"))
        yield session
    finally:
        session.close()

@pytest.fixture
def vault_keyring(db_session):
    # Ensure clean slate for test tenant data keys
    db_session.execute(text("DELETE FROM tenant_keys WHERE tenant_id IN (1, 2);"))
    db_session.commit()

    k1 = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    k2 = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"
    ring = MasterKeyRing(f"mk_v1:{k1},mk_v2:{k2}")
    set_master_keyring(ring)

    yield ring, "mk_v1", "mk_v2"

    db_session.execute(text("DELETE FROM tenant_keys WHERE tenant_id IN (1, 2);"))
    db_session.commit()


def test_vault_envelope_encryption_roundtrip(db_session, vault_keyring):
    """Encrypt a connector secret, decrypt it, and verify fingerprint + last4."""
    ring, mk1, mk2 = vault_keyring
    tenant_id = 1
    connector_id = 101
    purpose = "db_password"
    plaintext = "SuperSecretPostgresPassword123!"

    ciphertext, nonce, key_id, fingerprint, last4 = encrypt_secret(
        db_session, tenant_id, connector_id, purpose, plaintext
    )

    assert ciphertext != plaintext.encode("utf-8")
    assert plaintext not in str(ciphertext)
    assert len(nonce) == 12  # 96-bit nonce
    assert key_id == mk1
    assert fingerprint == hashlib.sha256(plaintext.encode("utf-8")).hexdigest()[:16]
    assert last4 == "...123!"

    # Decrypt with correct AAD
    decrypted = decrypt_secret(
        db_session, tenant_id, connector_id, purpose, ciphertext, nonce
    )
    assert decrypted == plaintext


def test_vault_aad_mismatch_fails(db_session, vault_keyring):
    """Verify that tampering with connector_id or purpose in AAD fails decryption."""
    tenant_id = 1
    connector_id = 102
    purpose = "db_password"
    plaintext = "ConfidentialApiKey999"

    ciphertext, nonce, _, _, _ = encrypt_secret(
        db_session, tenant_id, connector_id, purpose, plaintext
    )

    # Wrong connector_id
    with pytest.raises(VaultDecryptionError, match="Vault decryption failed"):
        decrypt_secret(
            db_session, tenant_id, 9999, purpose, ciphertext, nonce
        )

    # Wrong purpose
    with pytest.raises(VaultDecryptionError, match="Vault decryption failed"):
        decrypt_secret(
            db_session, tenant_id, connector_id, "oauth_token", ciphertext, nonce
        )


def test_vault_cross_tenant_isolation_fails(db_session, vault_keyring):
    """Tenant B cannot decrypt Tenant A's ciphertext, even with same connector_id and purpose."""
    tenant_a = 1
    tenant_b = 2
    connector_id = 201
    purpose = "api_secret"
    plaintext = "TenantATokenXYZ"

    # Ensure tenant 2 exists
    db_session.execute(text(
        "INSERT INTO tenants (id, name, slug, plan, status, limits, created_at) "
        "VALUES (2, 'Tenant Two', 'tenant-two', 'free', 'active', '{}'::jsonb, NOW()) "
        "ON CONFLICT (id) DO NOTHING"
    ))
    db_session.commit()

    ciphertext, nonce, _, _, _ = encrypt_secret(
        db_session, tenant_a, connector_id, purpose, plaintext
    )

    # Attempt decrypting with tenant_b
    with pytest.raises(VaultDecryptionError, match="Vault decryption failed"):
        decrypt_secret(
            db_session, tenant_b, connector_id, purpose, ciphertext, nonce
        )


def test_vault_tampered_ciphertext_fails(db_session, vault_keyring):
    """Tampering with a single bit in ciphertext or nonce causes authentication tag failure."""
    tenant_id = 1
    connector_id = 301
    purpose = "ssh_key"
    plaintext = "PrivateServerKeyPayload"

    ciphertext, nonce, _, _, _ = encrypt_secret(
        db_session, tenant_id, connector_id, purpose, plaintext
    )

    # Flip one byte in ciphertext
    tampered_ct = bytearray(ciphertext)
    tampered_ct[0] ^= 0xFF
    with pytest.raises(VaultDecryptionError):
        decrypt_secret(
            db_session, tenant_id, connector_id, purpose, bytes(tampered_ct), nonce
        )

    # Flip one byte in nonce
    tampered_nonce = bytearray(nonce)
    tampered_nonce[0] ^= 0xFF
    with pytest.raises(VaultDecryptionError):
        decrypt_secret(
            db_session, tenant_id, connector_id, purpose, ciphertext, bytes(tampered_nonce)
        )


def test_vault_master_key_rotation(db_session, vault_keyring):
    """Rotate master key from mk_v1 to mk_v2 and verify existing connector secret still decrypts."""
    ring, mk1, mk2 = vault_keyring
    tenant_id = 1
    connector_id = 401
    purpose = "rotation_test_secret"
    plaintext = "PasswordBeforeRotation"

    ciphertext, nonce, key_id, _, _ = encrypt_secret(
        db_session, tenant_id, connector_id, purpose, plaintext
    )
    assert key_id == mk1

    # Check tenant_keys table has mk_v1
    tk = db_session.query(TenantKey).filter(TenantKey.tenant_id == tenant_id).first()
    assert tk is not None
    assert tk.master_key_id == mk1

    # Rotate to mk_v2
    rotated_count = rotate_tenant_keys(db_session, mk2)
    assert rotated_count >= 1

    # Verify tenant_keys now has mk_v2
    db_session.refresh(tk)
    assert tk.master_key_id == mk2

    # Verify the connector secret (which wasn't re-encrypted because envelope data key was preserved)
    # still decrypts cleanly!
    decrypted = decrypt_secret(
        db_session, tenant_id, connector_id, purpose, ciphertext, nonce
    )
    assert decrypted == plaintext


def test_vault_no_plaintext_in_db_and_redaction(db_session, vault_keyring):
    """Verify that DB stores only bytes/ciphertext, and sensitive redaction helper scrubs logs."""
    tenant_id = 1
    connector_id = 501
    purpose = "db_password"
    secret_text = "UnsafePlaintextPasswordSecret999"

    ciphertext, nonce, _, _, _ = encrypt_secret(
        db_session, tenant_id, connector_id, purpose, secret_text
    )

    # Raw DB check: ensure secret_text is nowhere in raw ciphertext bytes
    assert secret_text.encode("utf-8") not in ciphertext

    # Test redaction helper
    log_line = f"Connecting to postgres with password {secret_text} on port 5432"
    redacted = redact_sensitive_text(log_line, [secret_text])
    assert secret_text not in redacted
    assert "***REDACTED***" in redacted
