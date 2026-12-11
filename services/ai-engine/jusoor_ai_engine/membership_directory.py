"""Read-only DB-API membership lookup with transaction-scoped Supabase subject context.

The supplied connection factory must connect as a dedicated, non-BYPASSRLS
database role granted SELECT only on the membership table. The caller must pass
only the subject returned by the verified Supabase JWT verifier.
"""
from __future__ import annotations

from typing import Callable
from uuid import UUID

from .humanitarian_governance import Role
from .server_authorization import Membership


class ReadOnlyMembershipDirectory:
    """Resolve one active membership under forced RLS; fail closed on all errors."""

    QUERY = """
        SELECT tenant_id::text, role, active
        FROM public.jusoor_memberships
        WHERE user_id = %s
          AND active IS TRUE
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
                # Multiple active memberships are ambiguous in this v1 contract.
                if len(rows) != 1:
                    return None
                tenant_id, role_name, active = rows[0]
                if active is not True:
                    return None
                tenant = str(UUID(str(tenant_id)))
                role = Role(str(role_name))
                return Membership(tenant_id=tenant, role=role, active=True)
            finally:
                connection.close()
        except Exception:
            # Never turn a database outage or malformed row into a privilege grant.
            return None
