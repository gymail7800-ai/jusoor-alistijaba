"""Transactional PostgreSQL writer for the Jusoor identity lifecycle draft.

Server-only DB-API adapter. Every mutation and its metadata-only audit row are
committed in one transaction. It accepts UUID references and never accepts raw
channel actor IDs or proof tokens.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from .identity_lifecycle import (
    ChannelBindingLifecycleRecord,
    IdentityLifecycleRepository,
    LifecycleAuditEvent,
    LifecycleError,
    MembershipLifecycleRecord,
)

class PostgresIdentityLifecycleRepository:
    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    @staticmethod
    def _uuid(value: str) -> str:
        from uuid import UUID
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError):
            raise LifecycleError("invalid identity reference") from None

    @staticmethod
    def _membership(row: tuple[Any, ...] | None) -> MembershipLifecycleRecord | None:
        if row is None:
            return None
        return MembershipLifecycleRecord(
            membership_ref=str(row[0]), organization_ref=str(row[1]),
            subject_ref=str(row[2]), role=row[3], status=row[4],
            created_by=str(row[5]),
            approved_by=str(row[6]) if row[6] is not None else None,
            approved_at=row[7],
        )

    @staticmethod
    def _binding(row: tuple[Any, ...] | None) -> ChannelBindingLifecycleRecord | None:
        if row is None:
            return None
        return ChannelBindingLifecycleRecord(
            binding_ref=str(row[0]), organization_ref=str(row[1]),
            subject_ref=str(row[2]), platform=row[3], bot_ref=row[4],
            actor_ref_hash=row[5], status=row[6],
            activated_by=str(row[7]) if row[7] is not None else None,
            activated_at=row[8],
        )

    @staticmethod
    def _audit(cur: Any, event: LifecycleAuditEvent) -> None:
        cur.execute(
            """INSERT INTO public.identity_lifecycle_audit
               (event_ref, action, organization_id, actor_user_id, target_user_id,
                resource_ref, occurred_at, reason_code)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (event.event_ref, event.action,
             PostgresIdentityLifecycleRepository._uuid(event.organization_ref),
             PostgresIdentityLifecycleRepository._uuid(event.actor_ref),
             PostgresIdentityLifecycleRepository._uuid(event.target_ref),
             event.resource_ref, event.occurred_at, event.reason_code),
        )

    def create_invited_membership(self, organization_ref: str, subject_ref: str,
                                  role: str, created_by: str,
                                  event: LifecycleAuditEvent) -> MembershipLifecycleRecord:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO public.organization_memberships
                       (organization_id, user_id, role, status, created_by)
                       VALUES (%s, %s, %s, 'invited', %s)
                       RETURNING id, organization_id, user_id, role, status,
                                 created_by, approved_by, approved_at""",
                    (self._uuid(organization_ref), self._uuid(subject_ref),
                     role, self._uuid(created_by)),
                )
                record = self._membership(cur.fetchone())
                assert record is not None
                self._audit(cur, event)
                return record

    def get_membership(self, membership_ref: str) -> MembershipLifecycleRecord | None:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, user_id, role, status,
                              created_by, approved_by, approved_at
                       FROM public.organization_memberships WHERE id = %s""",
                    (self._uuid(membership_ref),),
                )
                return self._membership(cur.fetchone())

    def activate_membership(self, membership_ref: str, approved_by: str,
                            approved_at: datetime,
                            event: LifecycleAuditEvent) -> MembershipLifecycleRecord:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, user_id, role, status,
                              created_by, approved_by, approved_at
                       FROM public.organization_memberships WHERE id = %s FOR UPDATE""",
                    (self._uuid(membership_ref),),
                )
                old = self._membership(cur.fetchone())
                if old is None or old.status != "invited":
                    raise LifecycleError("membership transition is not allowed")
                cur.execute(
                    """UPDATE public.organization_memberships
                       SET status = 'active', approved_by = %s, approved_at = %s,
                           updated_at = now()
                       WHERE id = %s
                       RETURNING id, organization_id, user_id, role, status,
                                 created_by, approved_by, approved_at""",
                    (self._uuid(approved_by), approved_at, self._uuid(membership_ref)),
                )
                result = self._membership(cur.fetchone())
                assert result is not None
                self._audit(cur, event)
                return result

    def transition_membership(self, membership_ref: str, new_status: str,
                              event: LifecycleAuditEvent) -> MembershipLifecycleRecord:
        allowed = {"suspended": {"active"}, "revoked": {"invited", "active", "suspended"}}
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, user_id, role, status,
                              created_by, approved_by, approved_at
                       FROM public.organization_memberships WHERE id = %s FOR UPDATE""",
                    (self._uuid(membership_ref),),
                )
                old = self._membership(cur.fetchone())
                if old is None or old.status not in allowed.get(new_status, set()):
                    raise LifecycleError("membership transition is not allowed")
                cur.execute(
                    """UPDATE public.organization_memberships
                       SET status = %s, updated_at = now()
                       WHERE id = %s
                       RETURNING id, organization_id, user_id, role, status,
                                 created_by, approved_by, approved_at""",
                    (new_status, self._uuid(membership_ref)),
                )
                result = self._membership(cur.fetchone())
                assert result is not None
                self._audit(cur, event)
                return result

    def create_pending_binding(self, organization_ref: str, subject_ref: str,
                               platform: str, bot_ref: str, actor_ref_hash: str,
                               event: LifecycleAuditEvent) -> ChannelBindingLifecycleRecord:
        if len(actor_ref_hash) != 64 or any(c not in "0123456789abcdef" for c in actor_ref_hash):
            raise LifecycleError("invalid channel binding digest")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO public.channel_bindings
                       (organization_id, user_id, platform, bot_ref, actor_ref_hash, status)
                       VALUES (%s, %s, %s, %s, %s, 'pending')
                       RETURNING id, organization_id, user_id, platform, bot_ref,
                                 actor_ref_hash, status, activated_by, activated_at""",
                    (self._uuid(organization_ref), self._uuid(subject_ref),
                     platform, bot_ref, actor_ref_hash),
                )
                record = self._binding(cur.fetchone())
                assert record is not None
                self._audit(cur, event)
                return record

    def get_binding(self, binding_ref: str) -> ChannelBindingLifecycleRecord | None:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, user_id, platform, bot_ref,
                              actor_ref_hash, status, activated_by, activated_at
                       FROM public.channel_bindings WHERE id = %s""",
                    (self._uuid(binding_ref),),
                )
                return self._binding(cur.fetchone())

    def activate_binding(self, binding_ref: str, activated_by: str,
                         activated_at: datetime,
                         event: LifecycleAuditEvent) -> ChannelBindingLifecycleRecord:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, user_id, platform, bot_ref,
                              actor_ref_hash, status, activated_by, activated_at
                       FROM public.channel_bindings WHERE id = %s FOR UPDATE""",
                    (self._uuid(binding_ref),),
                )
                old = self._binding(cur.fetchone())
                if old is None or old.status != "pending":
                    raise LifecycleError("channel binding transition is not allowed")
                cur.execute(
                    """UPDATE public.channel_bindings
                       SET status = 'active', activated_by = %s, activated_at = %s
                       WHERE id = %s
                       RETURNING id, organization_id, user_id, platform, bot_ref,
                                 actor_ref_hash, status, activated_by, activated_at""",
                    (self._uuid(activated_by), activated_at, self._uuid(binding_ref)),
                )
                result = self._binding(cur.fetchone())
                assert result is not None
                self._audit(cur, event)
                return result

    def revoke_binding(self, binding_ref: str,
                       event: LifecycleAuditEvent) -> ChannelBindingLifecycleRecord:
        """Revoke only while the caller still has active org membership.

        Authorization is rechecked under row locks in the same transaction as
        the state transition and audit insert. Owners may revoke their own link;
        only system admins may revoke another member's link.
        """
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT b.id, b.organization_id, b.user_id, b.platform,
                              b.bot_ref, b.actor_ref_hash, b.status,
                              b.activated_by, b.activated_at,
                              m.user_id, m.role, m.status
                       FROM public.channel_bindings AS b
                       JOIN public.organization_memberships AS m
                         ON m.organization_id = b.organization_id
                        AND m.user_id = %s
                       WHERE b.id = %s
                       FOR UPDATE OF b, m""",
                    (self._uuid(event.actor_ref), self._uuid(binding_ref)),
                )
                row = cur.fetchone()
                if row is None:
                    raise LifecycleError("channel binding authorization failed")
                old = self._binding(row[:9])
                member_user_id, member_role, member_status = row[9:12]
                if (
                    old is None
                    or member_status != "active"
                    or (
                        old.subject_ref != str(member_user_id)
                        and member_role != "system_admin"
                    )
                ):
                    raise LifecycleError("channel binding authorization failed")
                if (
                    old.status not in {"pending", "active"}
                    or old.organization_ref != event.organization_ref
                    or old.subject_ref != event.target_ref
                    or event.resource_ref != old.binding_ref
                    or event.action != "channel_binding_revoked"
                ):
                    raise LifecycleError("channel binding transition is not allowed")
                cur.execute(
                    """UPDATE public.channel_bindings
                       SET status = 'revoked', revoked_at = now()
                       WHERE id = %s
                       RETURNING id, organization_id, user_id, platform, bot_ref,
                                 actor_ref_hash, status, activated_by, activated_at""",
                    (self._uuid(binding_ref),),
                )
                result = self._binding(cur.fetchone())
                assert result is not None
                self._audit(cur, event)
                return result
