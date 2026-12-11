"""Tests for admin Gemini settings and per-assistant multi-LLM credential encryption."""

from types import SimpleNamespace

import config
from auth.dependencies import AuthContext, get_current_auth
from db import Assistant, Base, Tenant, User, get_db
from fastapi.testclient import TestClient
from generation.llm import AnthropicLLMClient, OpenAILLMClient, build_assistant_llm_client
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


def _make_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    t = Tenant(id=1, name="Default", slug="default", plan="free", status="active")
    u = User(
        id=1,
        email="admin@ragify.local",
        password_hash="x",
        display_name="Admin",
        status="active",
        is_platform_admin=True,
    )
    db.add_all([t, u])
    db.commit()
    return db


def test_admin_llm_settings_roundtrip(monkeypatch):
    import main as main_mod

    db = _make_db()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "env_key_1234")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    user = db.query(User).filter(User.id == 1).first()
    tenant = db.query(Tenant).filter(Tenant.id == 1).first()
    auth = AuthContext(
        user=user,
        tenant=tenant,
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=1, tenant_id=1),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: auth
    main_mod.app.dependency_overrides[get_db] = lambda: db
    client = TestClient(main_mod.app)
    try:
        r0 = client.get("/admin/llm-settings")
        assert r0.status_code == 200
        assert r0.json()["source"] == "env"
        assert r0.json()["gemini_api_key_hint"] == "••••1234"

        r1 = client.put(
            "/admin/llm-settings",
            json={"gemini_api_key": "AIzaSyTestKey9876", "gemini_model": "gemini-3.5-pro"},
        )
        assert r1.status_code == 200
        assert r1.json()["gemini_api_key_hint"] == "••••9876"
        assert r1.json()["gemini_model"] == "gemini-3.5-pro"
        assert config.GEMINI_API_KEY == "AIzaSyTestKey9876"
        assert config.GEMINI_MODEL == "gemini-3.5-pro"

        r2 = client.get("/admin/llm-settings")
        assert r2.status_code == 200
        assert r2.json()["source"] == "database"
    finally:
        main_mod.app.dependency_overrides.clear()
        db.close()


def test_assistant_multi_llm_config_encryption_and_client_builder():
    import main as main_mod

    db = _make_db()
    user = db.query(User).filter(User.id == 1).first()
    tenant = db.query(Tenant).filter(Tenant.id == 1).first()
    auth = AuthContext(
        user=user,
        tenant=tenant,
        membership=SimpleNamespace(role="owner"),
        role="owner",
        session=SimpleNamespace(id=1, tenant_id=1),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: auth
    main_mod.app.dependency_overrides[get_db] = lambda: db
    client = TestClient(main_mod.app)
    try:
        # OpenAI without key -> 400
        bad = client.post(
            "/assistants",
            json={
                "name": "No Key Bot",
                "slug": "no-key-bot",
                "model": "gpt-4o-mini",
                "llm_config": {"provider": "openai"},
            },
        )
        assert bad.status_code == 400

        # OpenAI with key -> encrypted in DB, masked in API response
        good = client.post(
            "/assistants",
            json={
                "name": "OpenAI Bot",
                "slug": "openai-bot",
                "model": "gpt-4o-mini",
                "llm_config": {
                    "provider": "openai",
                    "api_key": "sk-test-secret-4321",
                    "base_url": "https://api.openai.com/v1",
                },
            },
        )
        assert good.status_code == 200
        aid = good.json()["id"]

        detail = client.get(f"/assistants/{aid}").json()
        assert detail["llm_config"]["provider"] == "openai"
        assert detail["llm_config"]["has_api_key"] is True
        assert detail["llm_config"]["api_key_hint"] == "••••4321"
        assert "sk-test-secret-4321" not in str(detail)

        asst_row = db.query(Assistant).filter(Assistant.id == aid).first()
        llm_client = build_assistant_llm_client(asst_row)
        assert isinstance(llm_client, OpenAILLMClient)
        assert llm_client.api_key == "sk-test-secret-4321"

        # Switch to Anthropic
        upd = client.patch(
            f"/assistants/{aid}",
            json={
                "model": "claude-3-5-sonnet-latest",
                "llm_config": {"provider": "anthropic", "api_key": "sk-ant-9999"},
            },
        )
        assert upd.status_code == 200
        db.refresh(asst_row)
        llm_client2 = build_assistant_llm_client(asst_row)
        assert isinstance(llm_client2, AnthropicLLMClient)
        assert llm_client2.api_key == "sk-ant-9999"
    finally:
        main_mod.app.dependency_overrides.clear()
        db.close()
