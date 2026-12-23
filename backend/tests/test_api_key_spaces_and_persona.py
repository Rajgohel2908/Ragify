"""
Tests for per-API-key Knowledge Space scoping, personalization, and
disabling diagrams/sharing on /v1/chat.
"""

from fastapi.testclient import TestClient
from main import app
from db import SessionLocal, Tenant, User, Membership, Space, Source, SpaceSource, Document, Chunk, SourceVersion, IndexRun
import config
from auth.keys import generate_api_key
from auth.password import hash_password
from auth.session import create_session


client = TestClient(app)


def _setup_tenant_with_two_spaces():
    db = SessionLocal()
    try:
        tenant = Tenant(name="KeyScopeOrg", slug=f"keyscope-{id(db)}")
        db.add(tenant)
        db.flush()

        user = User(
            email=f"owner-{tenant.id}@example.com",
            password_hash=hash_password("TestPass1234!"),
            display_name="Owner",
        )
        db.add(user)
        db.flush()

        db.add(Membership(tenant_id=tenant.id, user_id=user.id, role="owner"))

        sp1 = Space(tenant_id=tenant.id, name="Seminar Space", slug="seminar-space")
        sp2 = Space(tenant_id=tenant.id, name="Finance Space", slug="finance-space")
        db.add_all([sp1, sp2])
        db.flush()

        src1 = Source(tenant_id=tenant.id, source_type="pdf", name="seminar.pdf", origin="upload")
        src2 = Source(tenant_id=tenant.id, source_type="pdf", name="finance.pdf", origin="upload")
        db.add_all([src1, src2])
        db.flush()

        db.add(SpaceSource(tenant_id=tenant.id, space_id=sp1.id, source_id=src1.id))
        db.add(SpaceSource(tenant_id=tenant.id, space_id=sp2.id, source_id=src2.id))

        sv1 = SourceVersion(tenant_id=tenant.id, source_id=src1.id, version_no=1)
        sv2 = SourceVersion(tenant_id=tenant.id, source_id=src2.id, version_no=1)
        db.add_all([sv1, sv2])
        db.flush()

        ir1 = IndexRun(
            tenant_id=tenant.id, source_id=src1.id, source_version=1,
            embed_model="all-MiniLM-L6-v2", embed_dim=384,
            chunk_size=500, chunk_overlap=50, chunk_count=1,
            status="completed", is_active=True,
        )
        ir2 = IndexRun(
            tenant_id=tenant.id, source_id=src2.id, source_version=1,
            embed_model="all-MiniLM-L6-v2", embed_dim=384,
            chunk_size=500, chunk_overlap=50, chunk_count=1,
            status="completed", is_active=True,
        )
        db.add_all([ir1, ir2])
        db.flush()

        d1 = Document(tenant_id=tenant.id, source_id=src1.id, version_no=1, title="seminar.pdf", content="National Seminar on AI at SSCCS Bhavnagar on 15 March.")
        d2 = Document(tenant_id=tenant.id, source_id=src2.id, version_no=1, title="finance.pdf", content="Quarterly budget is 50000 USD.")
        db.add_all([d1, d2])
        db.flush()

        c1 = Chunk(tenant_id=tenant.id, index_run_id=ir1.id, document_id=d1.id, source_id=src1.id, chunk_index=0, content="National Seminar on AI at SSCCS Bhavnagar on 15 March.", content_hash="h1", token_estimate=12)
        c2 = Chunk(tenant_id=tenant.id, index_run_id=ir2.id, document_id=d2.id, source_id=src2.id, chunk_index=0, content="Quarterly budget is 50000 USD.", content_hash="h2", token_estimate=8)
        db.add_all([c1, c2])
        db.commit()

        _rec, raw_session, raw_csrf = create_session(db, user_id=user.id, tenant_id=tenant.id)
        return tenant.id, user.id, sp1.id, sp2.id, raw_session, raw_csrf
    finally:
        db.close()


def test_api_key_space_scoping_and_no_diagrams_no_sharing():
    tenant_id, _uid, sp1_id, sp2_id, raw_session, raw_csrf = _setup_tenant_with_two_spaces()
    cookies = {
        config.RAGIFY_SESSION_COOKIE_NAME: raw_session,
        config.RAGIFY_CSRF_COOKIE_NAME: raw_csrf,
    }
    headers = {"X-Ragify-CSRF": raw_csrf}

    # 1. Create key scoped only to sp1_id with custom persona
    res = client.post(
        "/api-keys",
        cookies=cookies,
        headers=headers,
        json={
            "name": "Seminar Key",
            "kind": "sk",
            "allowed_space_ids": [sp1_id],
            "persona_config": {
                "assistant_name": "Seminar Helper",
                "tone": "concise",
                "custom_instructions": "Always reply concisely.",
                "response_language": "en",
                "allow_client_overrides": True,
            },
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    raw_sk = body["raw_key"]
    key_id = body["id"]
    assert body["allowed_space_ids"] == [sp1_id]

    # 2. Call /v1/chat WITHOUT assistant_slug (uses key's spaces & persona)
    chat_res = client.post(
        "/v1/chat",
        headers={"Authorization": f"Bearer {raw_sk}"},
        json={
            "message": "hello",
            "personalization": {"tone": "friendly", "assistant_name": "Website Bot"},
        },
    )
    assert chat_res.status_code == 200, chat_res.text
    cjson = chat_res.json()
    assert cjson["shareable"] is False
    assert cjson["diagrams_enabled"] is False
    assert cjson["assistant"]["name"] == "Website Bot"
    assert "diagram" not in (cjson["answer"] or "").lower()

    # 3. Ask about sp2-only content ("Quarterly budget") -> must not leak sp2
    q_res = client.post(
        "/v1/chat",
        headers={"Authorization": f"Bearer {raw_sk}"},
        json={"message": "What is the quarterly budget?"},
    )
    assert q_res.status_code == 200, q_res.text
    qjson = q_res.json()
    assert qjson["shareable"] is False
    assert qjson["diagrams_enabled"] is False
    assert "50000" not in (qjson.get("answer") or "")

    # 4. PATCH /api-keys/{id} updates spaces & persona
    patch_res = client.patch(
        f"/api-keys/{key_id}",
        cookies=cookies,
        headers=headers,
        json={"allowed_space_ids": [sp1_id, sp2_id]},
    )
    assert patch_res.status_code == 200, patch_res.text
    assert set(patch_res.json()["allowed_space_ids"]) == {sp1_id, sp2_id}
