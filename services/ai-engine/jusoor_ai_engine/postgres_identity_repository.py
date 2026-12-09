"""Read-only PostgreSQL adapters for the identity resolver.

The connection factory is a server-only dependency. Never construct it from
browser/channel input or expose database credentials to clients. This adapter
performs SELECTs only and deliberately has no membership/binding write methods.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from .identity_resolver import (
    ChannelBinding,
    MembershipRecord,
)


class CursorLike(Protocol):
    def execute(self, query: str, params: tuple[str, ...]) -> Any: ...
    def fetchall(self) -> list[tuple[Any, ...]]: ...
    def fetchone(self) -> tuple[Any, ...] | None: ...
    def __enter__(self) -> "CursorLike": ...
    def __exit__(self, *args: Any) -> Any: ...


class ConnectionLike(Protocol):
    def cursor(self) -> CursorLike: ...
    def __enter__(self) -> "ConnectionLike": ...
    def __exit__(self, *args: Any) -> Any: ...


ConnectionFactory = Callable[[], ConnectionLike]


class PostgresIdentityRepository:
    """Implements both resolver repository protocols with parameterized SELECTs."""

    def __init__(self, connection_factory: ConnectionFactory) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    def list_for_subject(self, subject_ref: str) -> list[MembershipRecord]:
        if not isinstance(subject_ref, str) or not subject_ref.strip():
            return []

        query = """
            SELECT user_id::text, organization_id::text, role, status
            FROM public.organization_memberships
            WHERE user_id = %s::uuid
            ORDER BY organization_id
        """
        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, (subject_ref,))
                rows = cursor.fetchall()

        return [
            MembershipRecord(
                subject_ref=str(user_id),
                organization_ref=str(organization_id),
                role=role,
                active=(status == "active"),
            )
            for user_id, organization_id, role, status in rows
        ]

    def list_bindings_for_organization(
        self, organization_ref: str, requester_ref: str
    ):
        """List only the caller's links, or all links for an active system admin.

        Membership status and the system-admin role are rechecked by this SQL
        query itself, avoiding a stale authorization decision between the API
        check and inventory read.
        """
        if not all(isinstance(value, str) and value.strip() for value in (
            organization_ref, requester_ref
        )):
            return []

        query = """
            SELECT b.id::text, b.organization_id::text, b.user_id::text,
                   b.platform, b.bot_ref, b.actor_ref_hash, b.status,
                   b.activated_by::text, b.activated_at
            FROM public.channel_bindings AS b
            JOIN public.organization_memberships AS caller
              ON caller.organization_id = b.organization_id
             AND caller.user_id = %s::uuid
             AND caller.status = 'active'
            WHERE b.organization_id = %s::uuid
              AND (
                b.user_id = caller.user_id
                OR caller.role = 'system_admin'
              )
            ORDER BY b.created_at DESC, b.id
        """
        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, (requester_ref, organization_ref))
                rows = cursor.fetchall()

        from .identity_lifecycle import ChannelBindingLifecycleRecord
        return [
            ChannelBindingLifecycleRecord(
                binding_ref=str(row[0]), organization_ref=str(row[1]),
                subject_ref=str(row[2]), platform=row[3], bot_ref=row[4],
                actor_ref_hash=row[5], status=row[6],
                activated_by=str(row[7]) if row[7] is not None else None,
                activated_at=row[8],
            )
            for row in rows
        ]

    def find_binding(
        self, platform: str, bot_ref: str, actor_ref_hash: str
    ) -> ChannelBinding | None:
        if not all(isinstance(value, str) and value.strip() for value in (
            platform, bot_ref, actor_ref_hash
        )):
            return None

        query = """
            SELECT platform, bot_ref, actor_ref_hash, user_id::text, status
            FROM public.channel_bindings
            WHERE platform = %s
              AND bot_ref = %s
              AND actor_ref_hash = %s
            LIMIT 1
        """
        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, (platform, bot_ref, actor_ref_hash))
                row = cursor.fetchone()

        if row is None:
            return None
        found_platform, found_bot, found_hash, user_id, status = row
        return ChannelBinding(
            platform=found_platform,
            bot_ref=found_bot,
            actor_ref_hash=found_hash,
            subject_ref=str(user_id),
            active=(status == "active"),
        )
