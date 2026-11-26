"""
backend/tests/test_route_security_policy.py — Default-deny route security policy test.

Automated policy test that inspects every registered route in FastAPI and asserts:
1. Every route either declares an explicit authentication dependency (get_current_auth, require_role, etc.), OR
2. Is registered in the explicit PUBLIC_ROUTE_ALLOWLIST with a documented security justification.

Adding any new route without explicit authentication or allowlisting will fail tests by default.
"""

from typing import List, Set, Tuple
import pytest
from fastapi.routing import APIRoute

from main import app
from auth.dependencies import get_current_auth, require_platform_admin, require_role

# Explicit allowlist of routes accessible without authentication.
# Format: (HTTP_METHOD, PATH, WRITTEN_JUSTIFICATION)
PUBLIC_ROUTE_ALLOWLIST: Set[Tuple[str, str, str]] = {
    # System / Health
    ("GET", "/", "Public service health check and heartbeat endpoint"),
    
    # Stage 1: Public Auth Lifecycle (/api/v1/auth and /auth)
    ("POST", "/api/v1/auth/signup", "Public user and workspace registration endpoint"),
    ("POST", "/api/v1/auth/verify-email", "Public email verification token consumption"),
    ("POST", "/api/v1/auth/login", "Public credential submission with Argon2id + dummy timing protection"),
    ("POST", "/api/v1/auth/forgot-password", "Public password reset request (constant-response, anti-enumeration)"),
    ("POST", "/api/v1/auth/reset-password", "Public password reset completion using single-use cryptographic token"),
    ("POST", "/api/v1/auth/accept-invite", "Public workspace invitation acceptance using single-use cryptographic token"),

    ("POST", "/auth/signup", "Public user and workspace registration endpoint (canonical)"),
    ("POST", "/auth/verify-email", "Public email verification token consumption (canonical)"),
    ("POST", "/auth/login", "Public credential submission with Argon2id + dummy timing protection (canonical)"),
    ("POST", "/auth/forgot-password", "Public password reset request (constant-response, anti-enumeration) (canonical)"),
    ("POST", "/auth/reset-password", "Public password reset completion using single-use cryptographic token (canonical)"),
    ("POST", "/auth/accept-invite", "Public workspace invitation acceptance using single-use cryptographic token (canonical)"),

    # Stage 3: Public Chat API & Hosted Assistant Routes
    ("POST", "/v1/session", "Public endpoint to exchange publishable API key for short-lived session token with Origin validation"),
    ("POST", "/v1/chat", "Public chat endpoint authenticating via Bearer chat session token or locus_sk_"),
    ("GET", "/v1/limits", "Public rate limit query authenticating via Bearer chat session token or locus_sk_"),
    ("POST", "/v1/hosted/{slug}/chat", "Public hosted assistant chat endpoint (IP rate-limited, public assistants only)"),

    # Legacy Phase 1-7 Endpoints (prior to multi-tenant RLS in Stage 2)
    ("POST", "/upload", "Legacy Phase 1 file upload demo endpoint (pending Stage 2 space binding)"),
    ("GET", "/reports/{file_id}", "Legacy Phase 1 single file report endpoint"),
    ("GET", "/reports", "Legacy Phase 1 file list report endpoint"),
    ("POST", "/ingest/url", "Legacy Phase 2 web crawler endpoint (pending Stage 2 space binding)"),
    ("GET", "/sources", "Legacy Phase 2 sources list endpoint"),
    ("GET", "/sources/{source_id}/documents", "Legacy Phase 2 documents list endpoint"),
    ("GET", "/sources/{source_id}/quality", "Legacy Phase 2 source quality report endpoint"),
    ("GET", "/documents/{doc_id}", "Legacy Phase 2 document content endpoint"),
    ("PUT", "/documents/{doc_id}/override", "Legacy Phase 5 document override update endpoint"),
    ("GET", "/documents/{doc_id}/override", "Legacy Phase 5 document override get endpoint"),
    ("DELETE", "/documents/{doc_id}/override", "Legacy Phase 5 document override delete endpoint"),
    ("POST", "/sources/{source_id}/roles/infer", "Legacy Phase 3 column role inference endpoint"),
    ("GET", "/sources/{source_id}/roles", "Legacy Phase 3 column role read endpoint"),
    ("PUT", "/sources/{source_id}/roles", "Legacy Phase 3 column role update endpoint"),
    ("POST", "/sources/{source_id}/proposals/generate", "Legacy Phase 3 proposal generation endpoint"),
    ("GET", "/sources/{source_id}/proposals", "Legacy Phase 3 proposal read endpoint"),
    ("POST", "/proposals/{proposal_id}/approve", "Legacy Phase 3 proposal approval endpoint"),
    ("POST", "/proposals/{proposal_id}/reject", "Legacy Phase 3 proposal rejection endpoint"),
    ("POST", "/sources/{source_id}/proposals/approve-all", "Legacy Phase 3 bulk proposal approval endpoint"),
    ("POST", "/sources/{source_id}/apply", "Legacy Phase 3 proposal application endpoint"),
    ("GET", "/sources/{source_id}/versions", "Legacy Phase 3 versions list endpoint"),
    ("GET", "/sources/{source_id}/versions/{version_no}/profile", "Legacy Phase 3 version profile endpoint"),
    ("GET", "/sources/{source_id}/diff", "Legacy Phase 3 version diff endpoint"),
    ("GET", "/sources/{source_id}/rows", "Legacy Phase 3 tabular rows endpoint"),
    ("POST", "/sources/{source_id}/index", "Legacy Phase 4 source indexing endpoint"),
    ("GET", "/sources/{source_id}/index-runs", "Legacy Phase 4 source index runs list endpoint"),
    ("POST", "/index/run", "Legacy Phase 4 index trigger endpoint"),
    ("GET", "/index/runs", "Legacy Phase 4 index runs list endpoint"),
    ("GET", "/index/stats", "Legacy Phase 4 index stats endpoint"),
    ("GET", "/index-runs/{index_run_id}/chunks", "Legacy Phase 4 index chunks list endpoint"),
    ("POST", "/query", "Legacy Phase 4 / Phase 5 query endpoint"),
    ("GET", "/queries", "Legacy Phase 4 query history list endpoint"),
    ("GET", "/queries/{query_id}", "Legacy Phase 4 single query detail endpoint"),
    ("GET", "/queries/{query_id}/trace", "Legacy Phase 4 query execution trace endpoint"),
    ("POST", "/route", "Legacy Phase 6 route classification endpoint"),
    ("POST", "/retrieve/compare", "Legacy Phase 5 retrieve comparison endpoint"),
    ("POST", "/kb-profile", "Legacy Phase 6B knowledge base profile endpoint"),
    ("GET", "/pipeline-configs", "Legacy Phase 6B pipeline configs list endpoint"),
    ("GET", "/pipeline-configs/compare", "Legacy Phase 6B pipeline configs comparison endpoint"),
    ("GET", "/pipeline-configs/{cfg_id}", "Legacy Phase 6B single pipeline config endpoint"),
    ("GET", "/pipeline-configs/{cfg_id}/graph", "Legacy Phase 6B pipeline config graph endpoint"),
    ("GET", "/recommendations", "Legacy Phase 6B recommendations list endpoint"),
    ("POST", "/recommendations", "Legacy Phase 6B recommendation trigger endpoint"),
    ("GET", "/recommendations/{rec_id}", "Legacy Phase 6B single recommendation endpoint"),
    ("POST", "/recommendations/{rec_id}/apply", "Legacy Phase 6B apply recommendation endpoint"),
    ("POST", "/recommendations/{rec_id}/approve", "Legacy Phase 6B approve recommendation endpoint"),
    ("POST", "/recommendations/{rec_id}/reject", "Legacy Phase 6B reject recommendation endpoint"),
    ("GET", "/eval/suites", "Legacy Phase 7 evaluation suites list endpoint"),
    ("POST", "/eval/suites", "Legacy Phase 7 evaluation suite creation endpoint"),
    ("GET", "/eval/suites/{id}", "Legacy Phase 7 evaluation suite detail endpoint"),
    ("POST", "/eval/suites/{id}/clone", "Legacy Phase 7 clone eval suite endpoint"),
    ("POST", "/eval/suites/{id}/items/draft", "Legacy Phase 7 eval items draft endpoint"),
    ("GET", "/eval/suites/{id}/items", "Legacy Phase 7 eval items list endpoint"),
    ("POST", "/eval/suites/{id}/items", "Legacy Phase 7 add item to suite endpoint"),
    ("POST", "/eval/suites/{id}/items/import", "Legacy Phase 7 import items endpoint"),
    ("POST", "/eval/suites/{id}/items/upload-csv", "Legacy Phase 7 upload CSV items endpoint"),
    ("PUT", "/eval/suites/{id}/items/{item_id}", "Legacy Phase 7 update item endpoint"),
    ("DELETE", "/eval/suites/{id}/items/{item_id}", "Legacy Phase 7 delete item endpoint"),
    ("GET", "/eval/suites/{id}/lint", "Legacy Phase 7 suite lint endpoint"),
    ("POST", "/eval/suites/{id}/split", "Legacy Phase 8.1 dev/holdout split endpoint"),
    ("PATCH", "/eval/items/{id}/review", "Legacy Phase 7 review item endpoint"),
    ("PATCH", "/eval/eval/items/{id}/review", "Legacy Phase 7 review item alias endpoint"),
    ("POST", "/eval/runs", "Legacy Phase 7 eval run trigger endpoint"),
    ("GET", "/eval/runs", "Legacy Phase 7 eval runs list endpoint"),
    ("GET", "/eval/runs/{id}", "Legacy Phase 7 eval run detail endpoint"),
    ("POST", "/eval/runs/{id}/cancel", "Legacy Phase 7 cancel eval run endpoint"),
    ("GET", "/eval/runs/{id}/report", "Legacy Phase 7 eval run report endpoint"),
    ("GET", "/eval/runs/{id}/results", "Legacy Phase 7 eval run results list endpoint"),
    ("GET", "/eval/runs/{id}/export.csv", "Legacy Phase 7 export results CSV endpoint"),
    ("GET", "/eval/compare", "Legacy Phase 7 eval runs compare endpoint"),
    ("GET", "/eval/report.md", "Legacy Phase 7 export report markdown endpoint"),
    ("POST", "/eval/matrix", "Legacy Phase 7 matrix run endpoint"),
    ("GET", "/eval/sources/{id}/text-units", "Legacy Phase 7 text units inspection endpoint"),
    ("POST", "/doctor/diagnose", "Legacy Phase 7 Doctor diagnostic endpoint"),
    ("GET", "/doctor/reports", "Legacy Phase 7 Doctor reports list endpoint"),
    ("POST", "/doctor/reports", "Legacy Phase 7 Doctor run report creation endpoint"),
    ("GET", "/doctor/reports/{id}", "Legacy Phase 7 Doctor report detail endpoint"),
    ("POST", "/doctor/findings/{id}/apply", "Legacy Phase 7 Doctor patch apply endpoint"),
    ("POST", "/doctor/findings/{id}/approve", "Legacy Phase 7 Doctor finding approve endpoint"),
    ("POST", "/doctor/findings/{id}/reject", "Legacy Phase 7 Doctor finding reject endpoint"),
    ("POST", "/doctor/findings/{id}/verify", "Legacy Phase 7 Doctor finding verify endpoint"),
    ("POST", "/doctor/verify", "Legacy Phase 7 Doctor verification endpoint"),
}

# Functions / callables recognized as authenticating a route
AUTH_DEPENDENCY_NAMES = {
    "get_current_auth",
    "require_role",
    "_role_checker",
    "require_platform_admin",
    "verify_api_key",
}


def _extract_all_routes(app_instance) -> List[APIRoute]:
    """Collect all unique APIRoute instances from FastAPI application."""
    routes: List[APIRoute] = []
    seen = set()

    for r in app_instance.routes:
        if isinstance(r, APIRoute):
            key = (tuple(sorted(r.methods)), r.path)
            if key not in seen:
                seen.add(key)
                routes.append(r)
    return routes


def _has_auth_dependency(route: APIRoute) -> bool:
    """Check if the route or any of its dependencies references an auth dependency."""
    dependant = getattr(route, "dependant", None)
    if not dependant:
        return False

    def check_deps(deps):
        for d in deps:
            call = getattr(d, "call", None)
            if call:
                call_name = getattr(call, "__name__", str(call))
                if call_name in AUTH_DEPENDENCY_NAMES or any(a in call_name for a in ("auth", "role", "admin", "api_key")):
                    return True
            if d.dependencies:
                if check_deps(d.dependencies):
                    return True
        return False

    # Check top-level and route-level dependencies
    if check_deps(dependant.dependencies):
        return True
    return False


def test_default_deny_all_routes_classified():
    """
    Assert that every route in the FastAPI application is either:
    1. Authenticated with an approved auth dependency, OR
    2. Explicitly registered in PUBLIC_ROUTE_ALLOWLIST with a justification.
    """
    routes = _extract_all_routes(app)
    assert len(routes) > 0, "No routes found in application"

    unclassified_routes = []

    # Map allowlist by (method, path)
    allowlist_lookup = {(method, path): justification for method, path, justification in PUBLIC_ROUTE_ALLOWLIST}

    classified_count = 0
    auth_protected_count = 0
    public_allowlist_count = 0

    print("\n" + "=" * 80)
    print("DEFAULT-DENY ROUTE SECURITY POLICY CLASSIFICATION REPORT")
    print("=" * 80)

    for route in sorted(routes, key=lambda r: r.path):
        is_auth = _has_auth_dependency(route)

        for method in route.methods:
            if method in ("OPTIONS", "HEAD"):
                continue

            pair = (method, route.path)
            if is_auth:
                auth_protected_count += 1
                classified_count += 1
                print(f"[AUTH PROTECTED] {method:<6} {route.path}")
            elif pair in allowlist_lookup:
                public_allowlist_count += 1
                classified_count += 1
                justification = allowlist_lookup[pair]
                print(f"[PUBLIC ALLOWED] {method:<6} {route.path:<40} (Justification: {justification})")
            else:
                unclassified_routes.append((method, route.path))
                print(f"[UNCLASSIFIED]  {method:<6} {route.path} <-- DEFAULT-DENY VIOLATION!")

    print("=" * 80)
    print(f"Total Routes Audited: {len(routes)}")
    print(f"Auth-Protected:       {auth_protected_count}")
    print(f"Publicly Allowlisted: {public_allowlist_count}")
    print(f"Unclassified:         {len(unclassified_routes)}")
    print("=" * 80 + "\n")

    if unclassified_routes:
        error_msg = (
            f"DEFAULT-DENY POLICY FAILURE: {len(unclassified_routes)} route(s) are neither "
            f"protected by an auth dependency nor explicitly registered in PUBLIC_ROUTE_ALLOWLIST:\n"
            + "\n".join(f"  - {m} {p}" for m, p in unclassified_routes)
            + "\nFix: Add an auth dependency or register in PUBLIC_ROUTE_ALLOWLIST with written justification."
        )
        pytest.fail(error_msg)
