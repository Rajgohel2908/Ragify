"""
backend/access/scope.py — Scope resolver and access boundary.
Stage C of Ragify Connections.

Controls what data classes ('public', 'user_scoped', 'private') each caller can reach
and enforces row-level ownership on user_scoped tables.
"""
import json
from enum import Enum
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from fastapi import Request, HTTPException

from access.tokens import verify_user_token, TokenValidationError


class ScopeType(str, Enum):
    ANONYMOUS = "anonymous"
    USER = "user"
    STAFF = "staff"


@dataclass
class Scope:
    """Resolved access scope for an incoming query or API request."""
    scope_type: ScopeType
    user_id: Optional[str] = None
    claims: Dict[str, Any] = field(default_factory=dict)
    simulate_as: Optional[Dict[str, Any]] = None

    @classmethod
    def anonymous(cls) -> "Scope":
        return cls(scope_type=ScopeType.ANONYMOUS)

    @classmethod
    def user(cls, sub: str, claims: Optional[Dict[str, Any]] = None) -> "Scope":
        return cls(scope_type=ScopeType.USER, user_id=str(sub), claims=claims or {})

    @classmethod
    def staff(cls, user_id: str, role: str = "member", simulate_as: Optional[Dict[str, Any]] = None) -> "Scope":
        claims = {"role": role}
        return cls(scope_type=ScopeType.STAFF, user_id=str(user_id), claims=claims, simulate_as=simulate_as)

    @property
    def is_anonymous(self) -> bool:
        if self.simulate_as and self.simulate_as.get("type") == "anonymous":
            return True
        return self.scope_type == ScopeType.ANONYMOUS

    @property
    def is_user(self) -> bool:
        if self.simulate_as:
            return self.simulate_as.get("type") == "user"
        return self.scope_type == ScopeType.USER

    @property
    def is_staff(self) -> bool:
        if self.simulate_as:
            return False  # when staff simulates, privileges drop to the simulated scope
        return self.scope_type == ScopeType.STAFF

    def allowed_access_classes(self) -> List[str]:
        """
        Return the list of data access classes this scope is permitted to query:
        - Anonymous: ['public']
        - End User: ['public', 'user_scoped']
        - Staff (unsimulated): ['public', 'user_scoped', 'private']
        """
        if self.simulate_as:
            sim_type = self.simulate_as.get("type")
            if sim_type == "anonymous":
                return ["public"]
            elif sim_type == "user":
                return ["public", "user_scoped"]
            elif sim_type == "staff":
                return ["public", "user_scoped", "private"]
            return ["public"]

        if self.scope_type == ScopeType.ANONYMOUS:
            return ["public"]
        elif self.scope_type == ScopeType.USER:
            return ["public", "user_scoped"]
        elif self.scope_type == ScopeType.STAFF:
            return ["public", "user_scoped", "private"]
        return ["public"]

    def effective_user_sub(self) -> Optional[str]:
        """
        Return the subject ID for row-level scoping if in a user-scoped context.
        Returns None for staff (who see all rows) and anonymous visitors.
        """
        if self.simulate_as:
            if self.simulate_as.get("type") == "user":
                return str(self.simulate_as.get("sub", ""))
            return None

        if self.scope_type == ScopeType.USER:
            return self.user_id
        return None

    def is_table_accessible(self, access_class: str) -> bool:
        """Check if this scope can read from a table with the given access_class."""
        return access_class in self.allowed_access_classes()


def parse_simulate_as_header(header_val: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Parse X-Locus-Simulate-As header.
    Formats:
    - 'anonymous'
    - 'user:123'
    - '{"type": "user", "sub": "123"}'
    """
    if not header_val or not header_val.strip():
        return None
    val = header_val.strip()
    if val.startswith("{"):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, dict) and "type" in parsed:
                return parsed
        except Exception:
            return None
    if val.lower() == "anonymous":
        return {"type": "anonymous"}
    if val.lower().startswith("user:"):
        sub = val.split(":", 1)[1].strip()
        return {"type": "user", "sub": sub}
    return None


def resolve_request_scope(
    request: Request,
    assistant: Optional[Any] = None,
    auth_context: Optional[Any] = None,
) -> Scope:
    """
    Resolve the caller's Scope from HTTP request headers, Assistant config, and Auth context.
    - If AuthContext is authenticated staff: resolves to Scope.staff (handles X-Locus-Simulate-As).
    - If X-Locus-User-Token is provided: verifies token against assistant.user_token_config.
      Fails closed (HTTP 401) on invalid/expired/forged tokens.
    - Otherwise: resolves to Scope.anonymous.
    """
    # 1. Internal / Console Staff AuthContext
    if auth_context and getattr(auth_context, "user_id", None):
        sim_header = request.headers.get("X-Locus-Simulate-As")
        simulate_as = parse_simulate_as_header(sim_header)
        role = getattr(auth_context, "role", "member")
        return Scope.staff(user_id=str(auth_context.user_id), role=role, simulate_as=simulate_as)

    # 2. End-User Token Header
    user_token = request.headers.get("X-Locus-User-Token")
    if user_token:
        if not assistant:
            raise HTTPException(
                status_code=400,
                detail={"error": "missing_assistant", "message": "Assistant context required to validate end-user token"}
            )
        token_config = getattr(assistant, "user_token_config", None) or {}
        try:
            claims = verify_user_token(user_token, token_config)
            return Scope.user(sub=claims.sub, claims=claims.claims)
        except TokenValidationError as tve:
            raise HTTPException(
                status_code=401,
                detail={"error": tve.code, "message": str(tve)}
            )

    # 3. Anonymous Visitor
    return Scope.anonymous()
