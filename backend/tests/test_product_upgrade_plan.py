"""
Tests for Ragify Product Upgrade (Quotas, Storage Cleanup, Global Index Runs,
Workspace Chat Assistant/BYO LLM Binding, and Settings Hub APIs).
"""

import io
import os
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import config
from auth.dependencies import AuthContext, get_current_auth
from auth.password import hash_password
from db import (
    Assistant,
    AssistantSpace,
    Base,
    ChatThread,
    Document,
    EmailToken,
    IndexRun,
    Membership,
    Source,
    Space,
    SpaceSource,
    Tenant,
    User,
    get_db,
)
from generation.llm import resolve_workspace_chat_llm, serialize_llm_config
from tests.test_phase_h5_verifier import FakeEmbedder, FakeLLMClient


@pytest.fixture
def upgrade_db(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = SessionLocal()

    tenant = Tenant(
        id=1,
        name="Acme Workspace",
        slug="acme",
        plan="free",
        status="active",
        limits={"max_documents": 3, "max_assistants": 5, "max_spaces": 10, "max_users": 10},
        settings={},
    )
    owner = User(
        id=10,
        email="owner@acme.test",
        password_hash=hash_password("StrongPassword#123"),
        display_name="Owner User",
        is_platform_admin=False,
        preferences={},
    )
    admin_user = User(
        id=11,
        email="admin@acme.test",
        password_hash=hash_password("StrongPassword#123"),
        display_name="Admin User",
        is_platform_admin=False,
        preferences={},
    )
    member = User(
        id=12,
        email="member@acme.test",
        password_hash=hash_password("StrongPassword#123"),
        display_name="Member User",
        is_platform_admin=False,
        preferences={},
    )
    platform_admin = User(
        id=13,
        email="super@acme.test",
        password_hash=hash_password("StrongPassword#123"),
        display_name="Platform Admin",
        is_platform_admin=True,
        preferences={},
    )
    session.add_all([tenant, owner, admin_user, member, platform_admin])
    session.flush()

    m_owner = Membership(user_id=owner.id, tenant_id=tenant.id, role="owner")
    m_admin = Membership(user_id=admin_user.id, tenant_id=tenant.id, role="admin")
    m_member = Membership(user_id=member.id, tenant_id=tenant.id, role="member")
    session.add_all([m_owner, m_admin, m_member])

    space = Space(id=100, tenant_id=tenant.id, name="Policies", slug="policies", description="HR Docs")
    session.add(space)
    session.commit()

    import main as main_mod
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "")

    def _override_db():
        try:
            yield session
        finally:
            pass

    main_mod.app.dependency_overrides[get_db] = _override_db
    try:
        yield session, main_mod, tenant, owner, admin_user, member, platform_admin, space
    finally:
        main_mod.app.dependency_overrides.clear()
        session.close()


def _make_auth(user, tenant, role: str) -> AuthContext:
    return AuthContext(
        user=user,
        tenant=tenant,
        membership=SimpleNamespace(role=role),
        role=role,
        session=SimpleNamespace(id=1, tenant_id=tenant.id, created_at=datetime.utcnow(), last_seen_at=datetime.utcnow(), expires_at=datetime.utcnow() + timedelta(days=1)),
    )


def test_3_doc_quota_enforced_bucket_cleanup_on_delete_and_admin_unlimited(upgrade_db, monkeypatch):
    db, main_mod, tenant, owner, admin_user, _member, platform_admin, _space = upgrade_db

    # Track storage deletions cleanly
    monkeypatch.setattr(config, "SUPABASE_URL", "https://fake.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "fake-secret")
    monkeypatch.setattr(config, "SUPABASE_BUCKET", "docs")
    uploaded_keys = []
    deleted_keys = []
    monkeypatch.setattr(main_mod, "upload_to_supabase", lambda k, c, content_type="": uploaded_keys.append(k) or k)
    monkeypatch.setattr(main_mod, "upload_file_to_supabase", lambda k, p, content_type="": uploaded_keys.append(k) or k)
    import storage as storage_mod
    monkeypatch.setattr(storage_mod, "delete_from_supabase", lambda k: deleted_keys.append(k))
    monkeypatch.setattr(main_mod, "delete_from_supabase", lambda k: deleted_keys.append(k))

    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(owner, tenant, "owner")
    client = TestClient(main_mod.app)

    # Upload 3 documents -> all succeed
    created_ids = []
    for i in range(3):
        r = client.post("/upload", files={"file": (f"doc_{i}.txt", f"Document {i} text content.".encode(), "text/plain")})
        assert r.status_code == 200, r.text
        created_ids.append(r.json()["source_id"])

    assert len(uploaded_keys) == 3

    # 4th upload as owner (non-admin) -> 403 error, zero "demo" wording
    r4 = client.post("/upload", files={"file": ("doc_3.txt", b"Fourth document", "text/plain")})
    assert r4.status_code == 403
    detail = r4.json()["detail"]
    assert "3 documents" in detail
    assert "demo" not in detail.lower()

    # Chunked upload init and URL ingest also blocked at 3/3
    r_init = client.post("/upload/init", json={"filename": "fourth.csv"})
    assert r_init.status_code == 403
    r_url = client.post("/ingest/url", json={"url": "https://example.com/docs", "max_pages": 1})
    assert r_url.status_code == 403

    # Delete 1st document -> deletes from Supabase Storage AND frees slot
    r_del = client.delete(f"/sources/{created_ids[0]}")
    assert r_del.status_code == 200
    assert len(deleted_keys) == 1
    assert deleted_keys[0] == uploaded_keys[0]

    r_replace = client.post("/upload", files={"file": ("replacement.txt", b"Replacement doc content.", "text/plain")})
    assert r_replace.status_code == 200

    # Admin role bypasses 3-doc limit
    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(admin_user, tenant, "admin")
    r_admin = client.post("/upload", files={"file": ("admin_4th.txt", b"Admin extra doc", "text/plain")})
    assert r_admin.status_code == 200

    # Platform admin also bypasses 3-doc limit
    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(platform_admin, tenant, "owner")
    r_super = client.post("/upload", files={"file": ("super_5th.txt", b"Superadmin extra doc", "text/plain")})
    assert r_super.status_code == 200


def test_list_workspace_index_runs_returns_source_names(upgrade_db):
    db, main_mod, tenant, owner, *_ = upgrade_db
    src = Source(tenant_id=tenant.id, source_type="file", name="Unit-4_BCA.pdf")
    db.add(src)
    db.flush()
    run = IndexRun(
        tenant_id=tenant.id,
        source_id=src.id,
        source_version=1,
        embed_model=config.EMBED_MODEL,
        embed_dim=config.EMBED_DIM_COLUMN,
        chunk_size=800,
        chunk_overlap=120,
        chunk_count=12,
        status="running",
    )
    db.add(run)
    db.commit()

    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(owner, tenant, "owner")
    client = TestClient(main_mod.app)
    r = client.get("/index-runs?status=running")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    assert items[0]["id"] == run.id
    assert items[0]["source_name"] == "Unit-4_BCA.pdf"
    assert items[0]["chunk_count"] == 12


def test_byo_llm_resolution_precedence_and_workspace_chat_assistant(upgrade_db):
    db, main_mod, tenant, owner, *_rest, space = upgrade_db
    from auth.mfa import encrypt_mfa_secret

    tenant.settings = {
        "llm": {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "api_key_encrypted": encrypt_mfa_secret("sk-workspace-secret"),
            "api_key_hint": "••••cret",
        }
    }
    owner.preferences = {
        "llm": {
            "provider": "anthropic",
            "model": "claude-3-5-sonnet-latest",
            "api_key_encrypted": encrypt_mfa_secret("sk-ant-personal"),
            "api_key_hint": "••••onal",
        }
    }
    asst = Assistant(
        tenant_id=tenant.id,
        name="Policy Bot",
        slug="policy-bot",
        model="gpt-4o",
        system_prompt='{"tone": "concise", "business_info": "Cite exact leave counts"}',
        user_token_config={
            "llm": {
                "provider": "openai",
                "api_key_encrypted": encrypt_mfa_secret("sk-assistant-secret"),
                "api_key_hint": "••••cret",
            }
        },
        starter_prompts=["How many leave days?"],
        allow_diagrams=False,
        strict_citations=True,
    )
    db.add(asst)
    db.commit()

    # 1. Assistant takes priority over Personal and Workspace
    c1, m1, info1 = resolve_workspace_chat_llm(user=owner, tenant=tenant, assistant=asst)
    assert info1["source"] == "assistant" and info1["provider"] == "openai" and m1 == "gpt-4o"
    assert c1 is not None

    # 2. Personal overrides Workspace when no assistant
    c2, m2, info2 = resolve_workspace_chat_llm(user=owner, tenant=tenant, assistant=None)
    assert info2["source"] == "personal" and info2["provider"] == "anthropic" and m2 == "claude-3-5-sonnet-latest"
    assert c2 is not None

    # 3. Workspace default when user has no personal override
    owner.preferences = {}
    c3, m3, info3 = resolve_workspace_chat_llm(user=owner, tenant=tenant, assistant=None)
    assert info3["source"] == "workspace" and info3["provider"] == "openai" and m3 == "gpt-4o-mini"
    assert c3 is not None

    # 4. Never leak raw API key in serialized view
    ser = serialize_llm_config(tenant.settings)
    assert ser["has_api_key"] is True
    assert "sk-workspace-secret" not in str(ser)

    # 5. Workspace thread binds assistant_id cleanly
    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(owner, tenant, "owner")
    client = TestClient(main_mod.app)
    tr = client.post("/workspace-chat/threads", json={"title": "Policy Chat", "assistant_id": asst.id})
    assert tr.status_code == 200
    assert tr.json()["assistant_id"] == asst.id
    got = client.get(f"/workspace-chat/threads/{tr.json()['id']}")
    assert got.status_code == 200
    assert got.json()["llm_info"]["source"] == "assistant"


def test_settings_hub_endpoints_usage_llm_team_and_profile(upgrade_db):
    db, main_mod, tenant, owner, admin_user, member, _plat, _space = upgrade_db
    main_mod.app.dependency_overrides[get_current_auth] = lambda: _make_auth(owner, tenant, "owner")
    client = TestClient(main_mod.app)

    # Rename workspace
    rw = client.patch(f"/tenants/{tenant.id}", json={"name": "Acme Updated", "slug": "acme-updated"})
    assert rw.status_code == 200 and rw.json()["slug"] == "acme-updated"

    # Usage endpoint returns clean limits without "demo"
    ru = client.get(f"/tenants/{tenant.id}/usage")
    assert ru.status_code == 200
    assert ru.json()["documents"]["max_documents"] == 3
    assert "demo" not in ru.text.lower()

    # Save personal & workspace BYO LLM (raw key never returned)
    rp = client.put(
        "/api/v1/auth/me/llm-settings",
        json={"provider": "openai", "model": "gpt-4o-mini", "api_key": "sk-test-1234567890"},
    )
    assert rp.status_code == 200
    assert rp.json()["llm"]["has_api_key"] is True
    assert rp.json()["llm"]["api_key_hint"] == "••••7890"
    assert "sk-test-1234567890" not in rp.text

    rwl = client.put(
        f"/tenants/{tenant.id}/llm-settings",
        json={"provider": "ollama", "model": "ollama/llama3.1", "base_url": "http://localhost:11434", "allow_diagrams": False},
    )
    assert rwl.status_code == 200
    assert rwl.json()["allow_diagrams"] is False

    # Change member role + prevent removing self
    rm = client.patch(f"/tenants/{tenant.id}/members/{member.id}", json={"role": "admin"})
    assert rm.status_code == 200 and rm.json()["role"] == "admin"
    r_self = client.delete(f"/tenants/{tenant.id}/members/{owner.id}")
    assert r_self.status_code == 400

    # Last owner cannot be demoted
    r_last_owner = client.patch(f"/tenants/{tenant.id}/members/{owner.id}", json={"role": "member"})
    assert r_last_owner.status_code == 400

    # Invite + resend + revoke
    ri = client.post(f"/tenants/{tenant.id}/invites", json={"email": "new.user@example.com", "role": "member"})
    assert ri.status_code == 201
    inv_id = ri.json()["id"]
    assert client.post(f"/tenants/{tenant.id}/invites/{inv_id}/resend").status_code == 200
    assert client.delete(f"/tenants/{tenant.id}/invites/{inv_id}").status_code == 200

    # Update profile & password
    rprof = client.patch("/api/v1/auth/me", json={"display_name": "Updated Owner", "chat_preferences": {"response_style": "concise", "auto_expand_citations": True}})
    assert rprof.status_code == 200 and rprof.json()["display_name"] == "Updated Owner"


def test_perform_indexing_after_pending_ocr_does_not_raise_detached_instance(upgrade_db, monkeypatch, tmp_path):
    """Regression: _resolve_pending_pdf_ocr must not detach Source before multilingual embed check."""
    import fitz
    from routers.indexing import perform_indexing

    db, _main_mod, tenant, *_ = upgrade_db
    pdf_path = tmp_path / "scan_sample.pdf"
    doc_pdf = fitz.open()
    page = doc_pdf.new_page()
    page.insert_text((72, 72), "Seminar Schedule")
    doc_pdf.save(str(pdf_path))
    doc_pdf.close()

    src = Source(tenant_id=tenant.id, source_type="file", name="scan_sample.pdf")
    db.add(src)
    db.flush()
    doc = Document(
        tenant_id=tenant.id,
        source_id=src.id,
        modality="ocr_pending",
        title="Page 1",
        content="",
        page_number=1,
        word_count=0,
        content_hash="pending",
        version_no=1,
        status="active",
        metadata_={"local_path": str(pdf_path)},
    )
    db.add(doc)
    db.commit()

    import parsers.pdf_parser as pdf_parser_mod
    monkeypatch.setattr(
        pdf_parser_mod,
        "ocr_pdf_page",
        lambda *a, **kw: {"text": "National Seminar at SSCCS Bhavnagar schedule details", "modality": "ocr", "confidence": 95.0},
    )
    import indexing.reembed as reembed_mod
    monkeypatch.setattr(reembed_mod, "choose_default_embed_model_for_source", lambda texts: "intfloat/multilingual-e5-small")
    import routers.indexing as indexing_mod
    monkeypatch.setattr(indexing_mod, "get_embedder", lambda model_name=None: FakeEmbedder(dim=384))

    run = perform_indexing(db, src.id, version=1)
    assert run.status == "completed"
    assert run.chunk_count >= 1
    assert run.embed_model == "intfloat/multilingual-e5-small"
