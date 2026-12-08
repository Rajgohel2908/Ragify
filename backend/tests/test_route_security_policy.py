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
    ("GET", "/health", "Lightweight public health check for load balancers"),
    ("GET", "/readyz", "Public readiness probe for load balancers and orchestrators"),
    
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
    ("POST", "/v1/feedback", "Public feedback submission endpoint for hosted and public chat answers"),
    ("GET", "/v1/hosted/{slug}/explain/{query_id}", "Public simplified explanation endpoint for public assistants only"),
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
                if call_name in AUTH_DEPENDENCY_NAMES or call_name == "_role_checker":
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
