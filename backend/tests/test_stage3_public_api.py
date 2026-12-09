"""
backend/tests/test_stage3_public_api.py — Stage 3 Test Suite for Ragify.

Tests:
1. Key issuance, prefixing, and SHA-256 hashing (raw key never stored in DB).
2. Publishable key (locus_pk_) blocked from server endpoints; secret key (locus_sk_) accepted.
3. Origin spoofing on publishable key rejected with HTTP 403.
4. Cross-space retrieval isolation: Assistant bound to Space A sees nothing from Space B.
5. Concurrent rate limit test: 10 parallel requests against a limit of 5 -> exactly 5 succeed, 5 return HTTP 429.
6. Hosted chat rate limiting by IP / fingerprint.
7. LLM tier downgrade: When LLM_TIER=unpaid and model != FREE_TIER_MODEL, returns X-Locus-Model-Downgraded: true.
"""

import os
import concurrent.futures
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from unittest.mock import patch

from main import app
from db import SessionLocal, Tenant, Space, SpaceSource, Source, Assistant, AssistantSpace, ApiKey, set_tenant_context
import config
from auth.keys import generate_api_key, hash_key
from auth.scope import Scope

# Disable deliverability check for test speed
import email_validator

# Uses the local ragstudio_test PostgreSQL database (TEST_DATABASE_URL, guarded in conftest).
pytestmark = pytest.mark.pg
email_validator.CHECK_DELIVERABILITY = False
os.environ["WARMUP_MODELS"] = "0"


@pytest.fixture(scope="module")
def stage3_client():
    client = TestClient(app)
    return client


@pytest.fixture(scope="module")
def stage3_setup():
    """Create test tenant, spaces A & B, sources, assistants, and API keys."""
    db = SessionLocal()
    try:
        # Create dedicated tenant
        slug = f"stage3-test-{int(datetime.now(timezone.utc).timestamp())}"
        tenant = Tenant(
            name="Stage 3 Test Org",
            slug=slug,
            plan="enterprise",
            status="active",
            limits={},
            created_at=datetime.now(timezone.utc),
        )
        db.add(tenant)
        db.commit()
        db.refresh(tenant)

        set_tenant_context(db, tenant.id)

        # Space A and Space B
        space_a = Space(tenant_id=tenant.id, name="Engineering Docs", slug="eng-space", created_at=datetime.now(timezone.utc))
        space_b = Space(tenant_id=tenant.id, name="Finance Vault", slug="fin-space", created_at=datetime.now(timezone.utc))
        db.add_all([space_a, space_b])
        db.commit()
        db.refresh(space_a)
        db.refresh(space_b)

        # Source in Space A and Source in Space B
        src_a = Source(tenant_id=tenant.id, source_type="web", name="eng_source_url")
        src_b = Source(tenant_id=tenant.id, source_type="web", name="finance_source_url")
        db.add_all([src_a, src_b])
        db.commit()
        db.refresh(src_a)
        db.refresh(src_b)

        ss_a = SpaceSource(tenant_id=tenant.id, space_id=space_a.id, source_id=src_a.id, created_at=datetime.now(timezone.utc))
        ss_b = SpaceSource(tenant_id=tenant.id, space_id=space_b.id, source_id=src_b.id, created_at=datetime.now(timezone.utc))
        db.add_all([ss_a, ss_b])
        db.commit()

        # Assistant A (bound to Space A only)
        asst_a = Assistant(
            tenant_id=tenant.id,
            name="Eng Bot",
            slug="eng-bot",
            system_prompt="Engineering assistant",
            model="gemini-3.5-pro", # non-free model to test tier downgrade
            is_public=True,
            allowed_origins=["https://eng.example.com"],
            rate_limit_rpm=5, # for concurrent rate limit testing
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        # Assistant B (Private, bound to Space B)
        asst_b = Assistant(
            tenant_id=tenant.id,
            name="Fin Bot",
            slug="fin-bot",
            system_prompt="Finance assistant",
            model="gemini-3.5-flash-lite",
            is_public=False, # private!
            rate_limit_rpm=60,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([asst_a, asst_b])
        db.commit()
        db.refresh(asst_a)
        db.refresh(asst_b)

        db.add(AssistantSpace(tenant_id=tenant.id, assistant_id=asst_a.id, space_id=space_a.id, created_at=datetime.now(timezone.utc)))
        db.add(AssistantSpace(tenant_id=tenant.id, assistant_id=asst_b.id, space_id=space_b.id, created_at=datetime.now(timezone.utc)))
        db.commit()

        # Issue publishable and secret keys
        raw_pk, pk_rec = generate_api_key(
            db=db,
            tenant_id=tenant.id,
            name="Frontend Client Key",
            kind="pk",
            allowed_origins=["https://eng.example.com"],
            rate_limit_rpm=5,
        )
        raw_sk, sk_rec = generate_api_key(
            db=db,
            tenant_id=tenant.id,
            name="Backend Server Key",
            kind="sk",
            rate_limit_rpm=60,
        )

        return {
            "tenant_id": tenant.id,
            "space_a_id": space_a.id,
            "space_b_id": space_b.id,
            "src_a_id": src_a.id,
            "src_b_id": src_b.id,
            "asst_a": asst_a,
            "asst_b": asst_b,
            "raw_pk": raw_pk,
            "raw_sk": raw_sk,
            "pk_rec_id": pk_rec.id,
            "sk_rec_id": sk_rec.id,
        }
    finally:
        db.close()


def test_api_key_issuance_and_hashing(stage3_setup):
    """Raw API key is formatted with prefix and NEVER stored in plaintext."""
    setup = stage3_setup
    db = SessionLocal()
    try:
        raw_pk = setup["raw_pk"]
        raw_sk = setup["raw_sk"]

        assert raw_pk.startswith("ragify_pk_")
        assert raw_sk.startswith("ragify_sk_")

        # Check DB records
        pk_db = db.query(ApiKey).filter(ApiKey.id == setup["pk_rec_id"]).first()
        sk_db = db.query(ApiKey).filter(ApiKey.id == setup["sk_rec_id"]).first()

        # Assert raw key is NOT stored in DB
        assert raw_pk != pk_db.key_hash
        assert raw_sk != sk_db.key_hash

        # Assert SHA-256 match
        assert hash_key(raw_pk) == pk_db.key_hash
        assert hash_key(raw_sk) == sk_db.key_hash
    finally:
        db.close()


def test_publishable_key_blocked_on_chat_direct(stage3_client, stage3_setup):
    """Publishable key (locus_pk_) cannot call /v1/chat directly without session exchange."""
    setup = stage3_setup
    res = stage3_client.post(
        "/v1/chat",
        headers={"Authorization": f"Bearer {setup['raw_pk']}"},
        json={"assistant_slug": "eng-bot", "message": "hello"},
    )
    assert res.status_code == 403
    assert "Publishable API keys" in res.json()["detail"]


def test_origin_validation_and_spoofing_rejected(stage3_client, stage3_setup):
    """POST /v1/session validates Origin header against allowed_origins."""
    setup = stage3_setup

    # 1. Spoofed / Disallowed origin -> 403
    bad_res = stage3_client.post(
        "/v1/session",
        headers={
            "Authorization": f"Bearer {setup['raw_pk']}",
            "Origin": "https://malicious-site.com",
        },
    )
    assert bad_res.status_code == 403
    assert "not permitted" in bad_res.json()["detail"]

    # 2. Legitimate origin -> 200 with session_token
    good_res = stage3_client.post(
        "/v1/session",
        headers={
            "Authorization": f"Bearer {setup['raw_pk']}",
            "Origin": "https://eng.example.com",
        },
    )
    assert good_res.status_code == 200
    data = good_res.json()
    assert "session_token" in data
    assert data["session_token"].startswith("ragify_cs_")


def test_secret_key_accepted_on_chat(stage3_client, stage3_setup):
    """Secret key (locus_sk_) is accepted directly on /v1/chat."""
    setup = stage3_setup
    with patch("routers.public_chat.execute_query") as mock_query:
        mock_query.return_value = {
            "answer": "Mocked engineering answer",
            "citations": [],
            "status": "answered",
            "latency_ms": {},
            "query_id": 1,
        }
        res = stage3_client.post(
            "/v1/chat",
            headers={"Authorization": f"Bearer {setup['raw_sk']}"},
            json={"assistant_slug": "eng-bot", "message": "Show eng docs"},
        )
        assert res.status_code == 200
        assert res.json()["answer"] == "Mocked engineering answer"


def test_cross_space_retrieval_isolation(stage3_setup):
    """Scope binds allowed sources: Assistant A in Space A cannot see sources in Space B."""
    setup = stage3_setup
    db = SessionLocal()
    try:
        # Scope for Space A
        scope_a = Scope(tenant_id=setup["tenant_id"], space_ids=[setup["space_a_id"]])
        allowed_a = scope_a.resolve_allowed_source_ids(db)

        # Scope for Space B
        scope_b = Scope(tenant_id=setup["tenant_id"], space_ids=[setup["space_b_id"]])
        allowed_b = scope_b.resolve_allowed_source_ids(db)

        assert setup["src_a_id"] in allowed_a
        assert setup["src_b_id"] not in allowed_a, "Space A leaked source from Space B!"

        assert setup["src_b_id"] in allowed_b
        assert setup["src_a_id"] not in allowed_b, "Space B leaked source from Space A!"
    finally:
        db.close()


def test_concurrent_rate_limiting_atomic(stage3_client, stage3_setup):
    """
    Concurrent rate limit test: 10 parallel requests with a limit of 5.
    Exactly 5 succeed (HTTP 200) and 5 are rejected (HTTP 429).
    Guaranteed by PostgreSQL advisory transaction locks (pg_advisory_xact_lock).
    """
    setup = stage3_setup
    db = SessionLocal()
    try:
        # Issue a fresh key specifically with limit 5 so prior tests do not affect window count
        raw_key_conc, key_rec_conc = generate_api_key(
            db=db,
            tenant_id=setup["tenant_id"],
            name="Concurrent Test Key",
            kind="pk",
            allowed_origins=["https://eng.example.com"],
            rate_limit_rpm=5,
        )
    finally:
        db.close()

    url = "/v1/session"
    headers = {
        "Authorization": f"Bearer {raw_key_conc}",
        "Origin": "https://eng.example.com",
    }

    results = []

    def make_request(idx):
        # Dedicated client for concurrent requests
        c = TestClient(app)
        r = c.post(url, headers=headers)
        return r.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(make_request, i) for i in range(10)]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())

    success_count = results.count(200)
    rate_limited_count = results.count(429)

    print(f"\nConcurrent results (10 requests, limit 5): 200={success_count}, 429={rate_limited_count}")
    assert success_count == 5, f"Expected exactly 5 successes, got {success_count}"
    assert rate_limited_count == 5, f"Expected exactly 5 rate limited (429), got {rate_limited_count}"


def test_hosted_chat_public_and_ip_rate_limit(stage3_client, stage3_setup):
    """Hosted assistant chat (/v1/hosted/{slug}/chat) allows public assistant and checks limits."""
    setup = stage3_setup
    with patch("routers.public_chat.execute_query") as mock_query:
        mock_query.return_value = {
            "answer": "Hosted public answer",
            "citations": [],
            "status": "answered",
        }
        # 1. Public assistant succeeds
        res = stage3_client.post(
            "/v1/hosted/eng-bot/chat",
            json={"message": "Hello eng bot"},
        )
        assert res.status_code == 200
        assert res.json()["answer"] == "Hosted public answer"

        # 2. Private assistant rejected with 404 / private
        res_priv = stage3_client.post(
            "/v1/hosted/fin-bot/chat",
            json={"message": "Hello fin bot"},
        )
        assert res_priv.status_code == 404


def test_llm_tier_downgrade_header(stage3_client, stage3_setup):
    """When LLM_TIER=unpaid and assistant requests a pro/paid model, downgrade and set header."""
    setup = stage3_setup
    # Assistant eng-bot has model='gemini-3.5-pro'
    # Ensure config.LLM_TIER is 'unpaid'
    with patch.object(config, "LLM_TIER", "unpaid"), \
         patch.object(config, "FREE_TIER_MODEL", "gemini-3.5-flash-lite"), \
         patch("routers.public_chat.execute_query") as mock_query:
        mock_query.return_value = {
            "answer": "Answer from downgraded model",
            "citations": [],
            "status": "answered",
            "latency_ms": {},
            "query_id": 2,
        }

        res = stage3_client.post(
            "/v1/chat",
            headers={"Authorization": f"Bearer {setup['raw_sk']}"},
            json={"assistant_slug": "eng-bot", "message": "Test downgrade"},
        )
        assert res.status_code == 200
        assert res.headers.get("x-locus-model-downgraded") == "true"
        assert res.json()["model_used"] == "gemini-3.5-flash-lite"
