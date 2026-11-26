"""
scope.py — Tenant and Space authorization scope.

Enforces:
- Scope dataclass {tenant_id, space_ids, user_sub}
- Every retrieval, crawler, profiling, ingestion and query operation accepts Scope and binds it.
- Cross-space leakage is strictly prevented by resolving and restricting to space-bound source IDs.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Set
from sqlalchemy.orm import Session
from sqlalchemy import text


@dataclass(frozen=True)
class Scope:
    tenant_id: int
    space_ids: List[int] = field(default_factory=list)
    user_sub: Optional[str] = None

    def has_space(self, space_id: int) -> bool:
        if not self.space_ids:
            return True
        return space_id in self.space_ids

    def resolve_allowed_source_ids(self, db: Session) -> Set[int]:
        """
        Query space_sources for this tenant and the allowed space_ids.
        Returns the set of allowed source_ids. If space_ids is empty,
        returns all sources owned by the tenant.
        """
        from db import SpaceSource, Source

        query = db.query(SpaceSource.source_id).filter(SpaceSource.tenant_id == self.tenant_id)
        if self.space_ids:
            query = query.filter(SpaceSource.space_id.in_(self.space_ids))
            return {r[0] for r in query.all()}

        # When space_ids is empty, return all sources linked in SpaceSource or directly owned by tenant
        space_source_ids = {r[0] for r in query.all()}
        direct_source_ids = {
            r[0] for r in db.query(Source.id).filter(Source.tenant_id == self.tenant_id).all()
        }
        if self.tenant_id == 1:
            default_ids = {
                r[0] for r in db.query(Source.id).filter(
                    (Source.tenant_id == 1) | (Source.tenant_id.is_(None))
                ).all()
            }
            return space_source_ids | direct_source_ids | default_ids

        return space_source_ids | direct_source_ids
