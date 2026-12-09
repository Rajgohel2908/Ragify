"""Tests for /admin/* Platform Administrator router."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from auth.dependencies import AuthContext, get_current_auth
from db import Base, Membership, QueryFeedback, QueryRecord, SessionRecord, Source, Tenant, User, get_db
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


def _make_sqlite_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    t1 = Tenant(id=1, name="Default Workspace", slug="default-workspace", plan="free", status="active", limits={"max_users": 10})
    db.add(t1)
    u_admin = User(
        id=1,
        email="admin@ragify.local",
        password_hash="x",
        display_name="Platform Admin",
        status="active",
        is_platform_admin=True,
    )
    u_member = User(
        id=2,
        email="member@ragify.local",
        password_hash="x",
        display_name="Regular User",
        status="active",
        is_platform_admin=False,
    )
    db.add_all([u_admin, u_member])
    db.flush()
    db.add_all([
        Membership(user_id=1, tenant_id=1, role="owner"),
        Membership(user_id=2, tenant_id=1, role="member"),
        Source(tenant_id=1, source_type="file", name="doc.pdf"),
        QueryRecord(
            tenant_id=1,
            question="What is RAG?",
            source_ids=[1],
            index_run_ids=[1],
            top_k=5,
            min_score=0.3,
            strategy="hybrid",
            route="semantic",
            answer_type="generated",
            status="answered",
            latency_ms={"total_ms": 120.5},
        ),
        QueryFeedback(tenant_id=1, query_id=1, rating="up"),
        SessionRecord(
            user_id=2,
            tenant_id=1,
            token_hash="tok2",
            csrf_token_hash="csrf2",
            idle_expires_at=datetime.utcnow() + timedelta(hours=1),
            expires_at=datetime.utcnow() + timedelta(days=1),
        ),
    ])
    db.commit()
    return db


def _client_as(db, is_admin: bool):
    import main as main_mod

    user = db.query(User).filter(User.id == (1 if is_admin else 2)).first()
    tenant = db.query(Tenant).filter(Tenant.id == 1).first()
    auth = AuthContext(
        user=user,
        tenant=tenant,
        membership=SimpleNamespace(role="owner" if is_admin else "member"),
        role="owner" if is_admin else "member",
        session=SimpleNamespace(id=1, tenant_id=1),
    )
    main_mod.app.dependency_overrides[get_current_auth] = lambda: auth
    main_mod.app.dependency_overrides[get_db] = lambda: db
    return TestClient(main_mod.app), main_mod.app


def test_admin_endpoints_reject_non_platform_admin():
    db = _make_sqlite_db()
    client, app = _client_as(db, is_admin=False)
    try:
        for path in ("/admin/overview", "/admin/tenants", "/admin/users", "/admin/system"):
            resp = client.get(path)
            assert resp.status_code == 403, f"Expected 403 for {path}, got {resp.status_code}"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_admin_overview_and_telemetry():
    db = _make_sqlite_db()
    client, app = _client_as(db, is_admin=True)
    try:
        resp = client.get("/admin/overview?days=7")
        assert resp.status_code == 200
        data = resp.json()
        assert data["kpis"]["total_tenants"] == 1
        assert data["kpis"]["total_users"] == 2
        assert data["kpis"]["total_sources"] == 1
        assert data["kpis"]["total_queries"] == 1
        assert data["kpis"]["csat_rate"] == 100.0
        assert len(data["queries_timeseries"]) == 7
        assert data["route_distribution"][0]["route"] == "semantic"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_admin_tenant_crud_and_user_controls():
    db = _make_sqlite_db()
    client, app = _client_as(db, is_admin=True)
    try:
        # Create tenant
        r_create = client.post("/admin/tenants", json={"name": "Acme Corp", "plan": "pro"})
        assert r_create.status_code == 201
        tid = r_create.json()["id"]
        assert r_create.json()["slug"] == "acme-corp"

        # Patch tenant
        r_patch = client.patch(f"/admin/tenants/{tid}", json={"status": "suspended", "limits": {"max_users": 50}})
        assert r_patch.status_code == 200
        assert r_patch.json()["status"] == "suspended"
        assert r_patch.json()["limits"]["max_users"] == 50

        # Cannot delete default tenant id=1
        assert client.delete("/admin/tenants/1").status_code == 400

        # Delete created tenant
        assert client.delete(f"/admin/tenants/{tid}").status_code == 200

        # Suspend user 2 and revoke sessions
        r_user = client.patch("/admin/users/2", json={"status": "suspended"})
        assert r_user.status_code == 200
        assert r_user.json()["status"] == "suspended"

        r_sess = client.delete("/admin/users/2/sessions")
        assert r_sess.status_code == 200
        assert r_sess.json()["revoked"] == 1

        # System health
        r_sys = client.get("/admin/system")
        assert r_sys.status_code == 200
        assert r_sys.json()["health"]["database"] is True
    finally:
        app.dependency_overrides.clear()
        db.close()
