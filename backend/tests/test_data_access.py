"""
backend/tests/test_data_access.py — Unit tests for Stage C Data Access & End-User Tokens.
"""
import os
import pytest
from access.tokens import verify_user_token, TokenValidationError, UserTokenConfig
from access.scope import Scope, ScopeType, parse_simulate_as_header
from scripts.make_test_user_token import generate_rsa_keypair, create_token


@pytest.fixture(scope="module")
def rsa_keys():
    priv, pub = generate_rsa_keypair()
    return {"priv": priv, "pub": pub}


def test_rsa_valid_token(rsa_keys):
    config = {
        "issuer": "https://auth.client.com",
        "audience": "locus-assistant-1",
        "algorithms": ["RS256"],
        "public_key": rsa_keys["pub"],
        "user_id_claim": "sub",
    }
    tok = create_token(
        sub="cust_42",
        key=rsa_keys["priv"],
        algorithm="RS256",
        issuer="https://auth.client.com",
        audience="locus-assistant-1",
    )
    claims = verify_user_token(tok, config)
    assert claims.sub == "cust_42"
    assert claims.claims["iss"] == "https://auth.client.com"
    assert claims.claims["aud"] == "locus-assistant-1"


def test_expired_token(rsa_keys):
    config = {
        "issuer": "https://auth.client.com",
        "audience": "locus-assistant-1",
        "algorithms": ["RS256"],
        "public_key": rsa_keys["pub"],
    }
    tok = create_token(
        sub="cust_42",
        key=rsa_keys["priv"],
        algorithm="RS256",
        issuer="https://auth.client.com",
        audience="locus-assistant-1",
        expires_in_seconds=-60,
    )
    with pytest.raises(TokenValidationError) as exc:
        verify_user_token(tok, config)
    assert exc.value.code == "token_expired"


def test_tampered_signature(rsa_keys):
    config = {
        "issuer": "https://auth.client.com",
        "audience": "locus-assistant-1",
        "algorithms": ["RS256"],
        "public_key": rsa_keys["pub"],
    }
    tok = create_token(
        sub="cust_42",
        key=rsa_keys["priv"],
        algorithm="RS256",
        issuer="https://auth.client.com",
        audience="locus-assistant-1",
        tamper=True,
    )
    with pytest.raises(TokenValidationError) as exc:
        verify_user_token(tok, config)
    assert exc.value.code == "invalid_signature"


def test_wrong_issuer_and_audience(rsa_keys):
    config = {
        "issuer": "https://auth.client.com",
        "audience": "locus-assistant-1",
        "algorithms": ["RS256"],
        "public_key": rsa_keys["pub"],
    }
    # Wrong issuer
    tok_wrong_iss = create_token(
        sub="cust_42",
        key=rsa_keys["priv"],
        algorithm="RS256",
        issuer="https://evil.issuer.com",
        audience="locus-assistant-1",
    )
    with pytest.raises(TokenValidationError) as exc1:
        verify_user_token(tok_wrong_iss, config)
    assert exc1.value.code == "invalid_issuer"

    # Wrong audience
    tok_wrong_aud = create_token(
        sub="cust_42",
        key=rsa_keys["priv"],
        algorithm="RS256",
        issuer="https://auth.client.com",
        audience="other-audience",
    )
    with pytest.raises(TokenValidationError) as exc2:
        verify_user_token(tok_wrong_aud, config)
    assert exc2.value.code == "invalid_audience"


def test_hs256_insecure_guard(monkeypatch):
    secret = "test-secret-12345678901234567890"
    config = {
        "issuer": "https://auth.client.com",
        "audience": "locus-assistant-1",
        "algorithms": ["HS256"],
        "public_key": secret,
    }
    tok = create_token(
        sub="cust_42",
        key=secret,
        algorithm="HS256",
        issuer="https://auth.client.com",
        audience="locus-assistant-1",
    )

    # When insecure dev tokens not allowed and not dev/test
    monkeypatch.setenv("ALLOW_INSECURE_DEV_TOKENS", "0")
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(TokenValidationError) as exc:
        verify_user_token(tok, config)
    assert exc.value.code == "insecure_algorithm"

    # When ALLOW_INSECURE_DEV_TOKENS=1
    monkeypatch.setenv("ALLOW_INSECURE_DEV_TOKENS", "1")
    claims = verify_user_token(tok, config)
    assert claims.sub == "cust_42"


def test_scope_permissions():
    # Anonymous scope
    anon = Scope.anonymous()
    assert anon.allowed_access_classes() == ["public"]
    assert anon.effective_user_sub() is None
    assert anon.is_table_accessible("public") is True
    assert anon.is_table_accessible("user_scoped") is False
    assert anon.is_table_accessible("private") is False

    # User scope
    user = Scope.user(sub="cust_99")
    assert user.allowed_access_classes() == ["public", "user_scoped"]
    assert user.effective_user_sub() == "cust_99"
    assert user.is_table_accessible("public") is True
    assert user.is_table_accessible("user_scoped") is True
    assert user.is_table_accessible("private") is False

    # Staff scope (unsimulated)
    staff = Scope.staff(user_id="staff_1", role="admin")
    assert staff.allowed_access_classes() == ["public", "user_scoped", "private"]
    assert staff.effective_user_sub() is None  # can view all
    assert staff.is_table_accessible("public") is True
    assert staff.is_table_accessible("user_scoped") is True
    assert staff.is_table_accessible("private") is True


def test_staff_simulate_as():
    # Staff simulating anonymous
    staff_as_anon = Scope.staff(user_id="staff_1", role="admin", simulate_as={"type": "anonymous"})
    assert staff_as_anon.allowed_access_classes() == ["public"]
    assert staff_as_anon.effective_user_sub() is None
    assert staff_as_anon.is_table_accessible("private") is False
    assert staff_as_anon.is_table_accessible("user_scoped") is False

    # Staff simulating user 77
    staff_as_user = Scope.staff(user_id="staff_1", role="admin", simulate_as={"type": "user", "sub": "77"})
    assert staff_as_user.allowed_access_classes() == ["public", "user_scoped"]
    assert staff_as_user.effective_user_sub() == "77"
    assert staff_as_user.is_table_accessible("private") is False


def test_parse_simulate_as_header():
    assert parse_simulate_as_header("anonymous") == {"type": "anonymous"}
    assert parse_simulate_as_header("user:bob_123") == {"type": "user", "sub": "bob_123"}
    assert parse_simulate_as_header('{"type": "user", "sub": "carol_456"}') == {"type": "user", "sub": "carol_456"}
    assert parse_simulate_as_header("") is None
    assert parse_simulate_as_header("invalid_junk") is None
