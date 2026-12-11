"""Read-only lookup of active Supabase organization memberships.

The connection must use a dedicated non-BYPASSRLS database role with SELECT
only on public.organization_memberships. The caller supplies only the subject
from a cryptographically verified Supabase JWT.

This adapter exposes the single-tenant v1 contract: zero or multiple active
memberships fail closed. Database roles are mapped explicitly; unsupported
roles (including system_admin) are never silently elevated or translated.
"""
from __future__ import annotations

from typing import Callable
from uuid import UUID

from .humanitarian_governance import Role
from .server_authorization import Membership


# Explicit least-privilege bridge from the existing database role vocabulary
# to the humanitarian API policy. Unlisted roles intentionally remain denied.
DATABASE_ROLE_MAP: dict[str, Role] = {
    "field_agent": Role.CASE_WORKER,
    "reviewer": Role.REVIEWER,
    "independent_auditor": Role.AUDITOR,
}


class ReadOnlyMembershipDirectory:
    """Resolve one active organization membership under RLS; fail closed."""

    QUERY = """
        SELECT organization_id::text, role, status
        FROM public.organization_memberships
        WHERE user_id = %s
          AND status = 'active'
        LIMIT 2
    """

    def __init__(self, connection_factory: Callable[[], object]) -> None:
        self._connection_factory = connection_factory

    def get_active_membership(self, subject: str) -> Membership | None:
        try:
            user_id = str(UUID(subject))
            connection = self._connection_factory()
            try:
                with connection:
                    with connection.cursor() as cursor:
                        # Transaction-local context consumed by auth.uid() in RLS.
                        cursor.execute(
                            "SELECT set_config('request.jwt.claim.sub', %s, true)",
                            (user_id,),
                        )
                        cursor.execute(self.QUERY, (user_id,))
                        rows = cursor.fetchall()
                # The current Principal contract carries one tenant only.
                if len(rows) != 1:
                    return None
                organization_id, database_role, status = rows[0]
                if status != "active":
                    return None
                tenant_id = str(UUID(str(organization_id)))
                role = DATABASE_ROLE_MAP.get(str(database_role))
                if role is None:
                    return None
                return Membership(tenant_id=tenant_id, role=role, active=True)
            finally:
                connection.close()
        except Exception:
            # Never turn an outage, malformed row, or unknown role into access.
            return None
