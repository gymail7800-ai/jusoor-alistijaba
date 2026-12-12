"""Transactional PostgreSQL adapter for the human approval draft.

Use only with a dedicated server login that SET ROLEs to
jusoor_approval_service. It stores no message body, only a keyed intent digest.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from .approval_workflow import (
    APPROVER_ROLES,
    ApprovalActor,
    ApprovalError,
    ApprovalExecution,
    ApprovalRequest,
)
from .authorization_policy import can_perform
from .channel_sessions import AuthorizedChannelSession


class HmacApprovalDigest:
    """Bind approvals to exact action context without persisting message text."""

    def __init__(self, key: bytes) -> None:
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("approval digest key must contain at least 32 bytes")
        self._key = key

    def digest(self, *, requester, action, record_ref, message_text) -> str:
        import hashlib
        import hmac
        import json

        payload = json.dumps(
            {
                "version": 1,
                "requester_ref": requester.subject_ref,
                "organization_ref": requester.organization_ref,
                "action": action,
                "record_ref": record_ref,
                "message_text": message_text,
            },
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        return hmac.new(self._key, payload, hashlib.sha256).hexdigest()


class PostgresApprovalRepository:
    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    @staticmethod
    def _uuid(value: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError):
            raise ApprovalError("invalid approval reference") from None

    @staticmethod
    def _request(row: tuple[Any, ...]) -> ApprovalRequest:
        return ApprovalRequest(
            approval_ref=str(row[0]),
            organization_ref=str(row[1]),
            requester_ref=str(row[2]),
            approver_ref=str(row[3]) if row[3] is not None else None,
            action=row[4],
            record_ref=row[5],
            status=row[6],
            expires_at=row[7],
            approved_at=row[8],
            consumed_at=row[9],
        )

    @staticmethod
    def _event(cur: Any, approval_id: str, organization_id: str,
               actor_user_id: str, event_type: str, occurred_at: datetime) -> None:
        cur.execute(
            """INSERT INTO public.gateway_approval_events
               (approval_id, organization_id, actor_user_id, event_type, occurred_at)
               VALUES (%s, %s, %s, %s, %s)""",
            (approval_id, organization_id, actor_user_id, event_type, occurred_at),
        )

    @staticmethod
    def _locked_memberships(cur: Any, organization_id: str,
                            user_ids: list[str]) -> dict[str, tuple[str, str]]:
        unique_ids = sorted(set(user_ids))
        cur.execute(
            """SELECT user_id, role, status
               FROM public.organization_memberships
               WHERE organization_id = %s AND user_id = ANY(%s::uuid[])
               ORDER BY user_id
               FOR UPDATE""",
            (organization_id, unique_ids),
        )
        return {str(row[0]): (row[1], row[2]) for row in cur.fetchall()}

    def create_request(
        self, *, requester: ApprovalActor, action: str,
        record_ref: str | None, intent_digest: str, now: datetime,
        expires_at: datetime,
    ) -> ApprovalRequest:
        organization_id = self._uuid(requester.organization_ref)
        requester_id = self._uuid(requester.subject_ref)
        if action not in APPROVER_ROLES or not can_perform(requester.role, action):
            raise ApprovalError("requester is not authorized for this action")
        if len(intent_digest) != 64 or any(c not in "0123456789abcdef" for c in intent_digest):
            raise ApprovalError("invalid approval intent digest")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                memberships = self._locked_memberships(
                    cur, organization_id, [requester_id]
                )
                current = memberships.get(requester_id)
                if current != (requester.role, "active"):
                    raise ApprovalError("active requester membership required")
                cur.execute(
                    """INSERT INTO public.gateway_approval_requests
                       (organization_id, requester_user_id, action, record_ref,
                        intent_digest, status, created_at, expires_at)
                       VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s)
                       RETURNING id, organization_id, requester_user_id,
                                 approver_user_id, action, record_ref, status,
                                 expires_at, approved_at, consumed_at""",
                    (organization_id, requester_id, action, record_ref,
                     intent_digest, now, expires_at),
                )
                row = cur.fetchone()
                self._event(cur, str(row[0]), organization_id, requester_id,
                            "requested", now)
                return self._request(row)

    def approve_request(
        self, *, approval_ref: str, approver: ApprovalActor, now: datetime,
    ) -> ApprovalRequest:
        approval_id = self._uuid(approval_ref)
        organization_id = self._uuid(approver.organization_ref)
        approver_id = self._uuid(approver.subject_ref)
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, requester_user_id,
                              approver_user_id, action, record_ref, status,
                              expires_at, approved_at, consumed_at
                       FROM public.gateway_approval_requests
                       WHERE id = %s AND organization_id = %s
                       FOR UPDATE""",
                    (approval_id, organization_id),
                )
                row = cur.fetchone()
                if row is None:
                    raise ApprovalError("approval request unavailable")
                request = self._request(row)
                if request.status != "pending":
                    raise ApprovalError("approval request is no longer pending")
                if request.expires_at <= now:
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'expired' WHERE id = %s
                           RETURNING id, organization_id, requester_user_id,
                                     approver_user_id, action, record_ref, status,
                                     expires_at, approved_at, consumed_at""",
                        (approval_id,),
                    )
                    expired_row = cur.fetchone()
                    self._event(cur, approval_id, organization_id, approver_id,
                                "expired", now)
                    return self._request(expired_row)
                if request.requester_ref == approver_id:
                    raise ApprovalError("requester cannot approve own action")
                memberships = self._locked_memberships(
                    cur, organization_id, [request.requester_ref, approver_id]
                )
                requester_membership = memberships.get(request.requester_ref)
                approver_membership = memberships.get(approver_id)
                if (
                    requester_membership is None
                    or requester_membership[1] != "active"
                    or not can_perform(requester_membership[0], request.action)
                    or approver_membership is None
                    or approver_membership[1] != "active"
                    or approver_membership[0] not in APPROVER_ROLES[request.action]
                    or approver_membership[0] != approver.role
                ):
                    raise ApprovalError("independent eligible approver required")
                cur.execute(
                    """UPDATE public.gateway_approval_requests
                       SET status = 'approved', approver_user_id = %s, approved_at = %s
                       WHERE id = %s
                       RETURNING id, organization_id, requester_user_id,
                                 approver_user_id, action, record_ref, status,
                                 expires_at, approved_at, consumed_at""",
                    (approver_id, now, approval_id),
                )
                approved_row = cur.fetchone()
                self._event(cur, approval_id, organization_id, approver_id,
                            "approved", now)
                return self._request(approved_row)


    def reject_request(
        self, *, approval_ref: str, approver: ApprovalActor, now: datetime,
    ) -> ApprovalRequest:
        approval_id = self._uuid(approval_ref)
        organization_id = self._uuid(approver.organization_ref)
        approver_id = self._uuid(approver.subject_ref)
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, organization_id, requester_user_id,
                              approver_user_id, action, record_ref, status,
                              expires_at, approved_at, consumed_at
                       FROM public.gateway_approval_requests
                       WHERE id = %s AND organization_id = %s
                       FOR UPDATE""",
                    (approval_id, organization_id),
                )
                row = cur.fetchone()
                if row is None:
                    raise ApprovalError("approval request unavailable")
                request = self._request(row)
                if request.status != "pending":
                    raise ApprovalError("approval request is no longer pending")
                if request.expires_at <= now:
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'expired' WHERE id = %s
                           RETURNING id, organization_id, requester_user_id,
                                     approver_user_id, action, record_ref, status,
                                     expires_at, approved_at, consumed_at""",
                        (approval_id,),
                    )
                    expired_row = cur.fetchone()
                    self._event(cur, approval_id, organization_id, approver_id,
                                "expired", now)
                    return self._request(expired_row)
                if request.requester_ref == approver_id:
                    raise ApprovalError("requester cannot reject own action")
                memberships = self._locked_memberships(
                    cur, organization_id, [request.requester_ref, approver_id]
                )
                requester_membership = memberships.get(request.requester_ref)
                approver_membership = memberships.get(approver_id)
                if (
                    requester_membership is None
                    or requester_membership[1] != "active"
                    or not can_perform(requester_membership[0], request.action)
                    or approver_membership is None
                    or approver_membership[1] != "active"
                    or approver_membership[0] not in APPROVER_ROLES[request.action]
                    or approver_membership[0] != approver.role
                ):
                    raise ApprovalError("independent eligible approver required")
                cur.execute(
                    """UPDATE public.gateway_approval_requests
                       SET status = 'rejected'
                       WHERE id = %s
                       RETURNING id, organization_id, requester_user_id,
                                 approver_user_id, action, record_ref, status,
                                 expires_at, approved_at, consumed_at""",
                    (approval_id,),
                )
                rejected_row = cur.fetchone()
                self._event(cur, approval_id, organization_id, approver_id,
                            "rejected", now)
                return self._request(rejected_row)

    def consume_approval(
        self, *, requester: ApprovalActor, action: str,
        record_ref: str | None, intent_digest: str, now: datetime,
    ) -> bool:
        organization_id = self._uuid(requester.organization_ref)
        requester_id = self._uuid(requester.subject_ref)
        if not can_perform(requester.role, action) or action not in APPROVER_ROLES:
            return False
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                # Lock approval first, then both memberships in stable order.
                # approve_request uses the same order to avoid deadlocks.
                cur.execute(
                    """SELECT id, organization_id, requester_user_id,
                              approver_user_id, action, record_ref, status,
                              expires_at, approved_at, consumed_at
                       FROM public.gateway_approval_requests
                       WHERE organization_id = %s AND requester_user_id = %s
                         AND action = %s AND record_ref IS NOT DISTINCT FROM %s
                         AND intent_digest = %s AND status = 'approved'
                       ORDER BY CASE WHEN status = 'approved' THEN 0 ELSE 1 END,
                                approved_at DESC, created_at DESC
                       LIMIT 1 FOR UPDATE""",
                    (organization_id, requester_id, action, record_ref, intent_digest),
                )
                row = cur.fetchone()
                if row is None:
                    return False
                request = self._request(row)
                approval_id = request.approval_ref

                if request.expires_at <= now:
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'expired' WHERE id = %s""",
                        (approval_id,),
                    )
                    self._event(cur, approval_id, organization_id, requester_id,
                                "expired", now)
                    return False

                if request.approver_ref is None:
                    return False
                memberships = self._locked_memberships(
                    cur, organization_id, [requester_id, request.approver_ref]
                )
                requester_membership = memberships.get(requester_id)
                approver_membership = memberships.get(request.approver_ref)
                if (
                    requester_membership != (requester.role, "active")
                    or not can_perform(requester.role, action)
                    or approver_membership is None
                    or approver_membership[1] != "active"
                    or approver_membership[0] not in APPROVER_ROLES[action]
                ):
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'revoked' WHERE id = %s""",
                        (approval_id,),
                    )
                    self._event(cur, approval_id, organization_id, requester_id,
                                "revoked", now)
                    return False

                cur.execute(
                    """UPDATE public.gateway_approval_requests
                       SET status = 'consumed', consumed_at = %s
                       WHERE id = %s
                       RETURNING id""",
                    (now, approval_id),
                )
                self._event(cur, approval_id, organization_id, requester_id,
                            "consumed", now)
                return True

    def enqueue_approved_execution(
        self, *, requester: ApprovalActor, action: str,
        record_ref: str | None, intent_digest: str, now: datetime,
        channel_session: AuthorizedChannelSession,
    ) -> ApprovalExecution | None:
        """Consume approval and enqueue execution atomically; safe to retry."""
        organization_id = self._uuid(requester.organization_ref)
        requester_id = self._uuid(requester.subject_ref)
        if (
            action not in APPROVER_ROLES
            or not can_perform(requester.role, action)
            or not isinstance(channel_session, AuthorizedChannelSession)
            or channel_session.organization_ref != organization_id
            or channel_session.subject_ref != requester_id
            or channel_session.expires_at <= now
            or channel_session.idle_expires_at <= now
        ):
            return None
        try:
            binding_id = self._uuid(channel_session.binding_ref)
            session_id = self._uuid(channel_session.session_ref)
        except ApprovalError:
            return None
        if len(intent_digest) != 64 or any(c not in "0123456789abcdef" for c in intent_digest):
            return None
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT b.id::text, b.organization_id::text, b.user_id::text,
                              b.status, b.platform, b.bot_ref,
                              s.id::text, s.organization_id::text, s.user_id::text,
                              s.binding_id::text, s.status, s.platform, s.bot_ref,
                              s.expires_at, s.idle_expires_at
                       FROM public.channel_bindings AS b
                       JOIN public.channel_sessions AS s ON s.binding_id = b.id
                       WHERE b.id = %s::uuid AND s.id = %s::uuid
                       FOR UPDATE OF b, s""",
                    (binding_id, session_id),
                )
                channel = cur.fetchone()
                if channel is None or (
                    str(channel[0]) != binding_id
                    or str(channel[1]) != organization_id
                    or str(channel[2]) != requester_id
                    or channel[3] != "active"
                    or channel[4] != channel_session.platform
                    or channel[5] != channel_session.bot_ref
                    or str(channel[6]) != session_id
                    or str(channel[7]) != organization_id
                    or str(channel[8]) != requester_id
                    or str(channel[9]) != binding_id
                    or channel[10] != "active"
                    or channel[11] != channel_session.platform
                    or channel[12] != channel_session.bot_ref
                    or channel[13] <= now
                    or channel[14] <= now
                ):
                    return None
                cur.execute(
                    """SELECT id, organization_id, requester_user_id,
                              approver_user_id, action, record_ref, status,
                              expires_at, approved_at, consumed_at
                       FROM public.gateway_approval_requests
                       WHERE organization_id = %s AND requester_user_id = %s
                         AND action = %s AND record_ref IS NOT DISTINCT FROM %s
                         AND intent_digest = %s AND status IN ('approved', 'consumed')
                       ORDER BY CASE WHEN status = 'approved' THEN 0 ELSE 1 END,
                                approved_at DESC, created_at DESC
                       LIMIT 1 FOR UPDATE""",
                    (organization_id, requester_id, action, record_ref, intent_digest),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                request = self._request(row)
                approval_id = request.approval_ref

                # Recover the original receipt after a lost response. Never
                # recreate an outbox item for an already consumed approval.
                if request.status == "consumed":
                    cur.execute(
                        """SELECT id, idempotency_key, status,
                                  channel_binding_id::text, channel_session_id::text
                           FROM public.gateway_execution_outbox
                           WHERE approval_id = %s""",
                        (approval_id,),
                    )
                    existing = cur.fetchone()
                    if (
                        existing is None
                        or existing[2] not in {"queued", "processing", "succeeded", "failed", "unknown"}
                        or existing[3] != binding_id
                        or existing[4] != session_id
                    ):
                        return None
                    return ApprovalExecution(
                        execution_ref=str(existing[0]),
                        idempotency_key=existing[1],
                        status=existing[2],
                    )

                if request.expires_at <= now:
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'expired' WHERE id = %s""",
                        (approval_id,),
                    )
                    self._event(cur, approval_id, organization_id, requester_id,
                                "expired", now)
                    return None
                if request.approver_ref is None:
                    return None

                memberships = self._locked_memberships(
                    cur, organization_id, [requester_id, request.approver_ref]
                )
                requester_membership = memberships.get(requester_id)
                approver_membership = memberships.get(request.approver_ref)
                if (
                    requester_membership != (requester.role, "active")
                    or approver_membership is None
                    or approver_membership[1] != "active"
                    or approver_membership[0] not in APPROVER_ROLES[action]
                ):
                    cur.execute(
                        """UPDATE public.gateway_approval_requests
                           SET status = 'revoked' WHERE id = %s""",
                        (approval_id,),
                    )
                    self._event(cur, approval_id, organization_id, requester_id,
                                "revoked", now)
                    return None

                cur.execute(
                    """UPDATE public.gateway_approval_requests
                       SET status = 'consumed', consumed_at = %s
                       WHERE id = %s AND status = 'approved'
                       RETURNING id""",
                    (now, approval_id),
                )
                if cur.fetchone() is None:
                    return None
                self._event(cur, approval_id, organization_id, requester_id,
                            "consumed", now)

                idempotency_key = f"approval:{approval_id}"
                cur.execute(
                    """INSERT INTO public.gateway_execution_outbox
                       (approval_id, organization_id, requester_user_id, action,
                        record_ref, intent_digest, idempotency_key, status,
                        channel_binding_id, channel_session_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, 'queued', %s, %s)
                       RETURNING id, idempotency_key, status""",
                    (approval_id, organization_id, requester_id, action,
                     record_ref, intent_digest, idempotency_key,
                     binding_id, session_id),
                )
                execution = cur.fetchone()
                cur.execute(
                    """INSERT INTO public.gateway_execution_events
                       (execution_id, organization_id, event_type,
                        occurred_at, attempt_number)
                       VALUES (%s, %s, 'queued', %s, 0)""",
                    (execution[0], organization_id, now),
                )
                return ApprovalExecution(
                    execution_ref=str(execution[0]),
                    idempotency_key=execution[1],
                    status="queued",
                )
