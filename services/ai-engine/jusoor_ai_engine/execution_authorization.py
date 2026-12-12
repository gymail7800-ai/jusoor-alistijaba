"""Fresh server-side authorization guard for queued approved actions."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from .approval_workflow import APPROVER_ROLES
from .authorization_policy import can_perform
from .gateway_policy import RECORD_SCOPED_ACTIONS
from .execution_outbox import ExecutionJob


class PostgresExecutionAuthorizationGuard:
    """Re-check consumed approval and both active memberships before dispatch."""

    def __init__(
        self, connection_factory: Callable[[], Any], *,
        record_access: Callable[[ExecutionJob], bool] | None = None,
    ) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory
        self._record_access = record_access

    def __call__(self, job: ExecutionJob) -> bool:
        if (
            not isinstance(job, ExecutionJob)
            or not job.channel_binding_ref
            or not job.channel_session_ref
        ):
            return False
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT approval.status, approval.approver_user_id,
                              requester.role, requester.status,
                              approver.role, approver.status,
                              binding.id::text, binding.organization_id::text,
                              binding.user_id::text, binding.status,
                              session.id::text, session.organization_id::text,
                              session.user_id::text, session.binding_id::text,
                              session.status, session.expires_at, session.idle_expires_at
                       FROM public.gateway_approval_requests AS approval
                       LEFT JOIN public.organization_memberships AS requester
                         ON requester.organization_id = approval.organization_id
                        AND requester.user_id = approval.requester_user_id
                       LEFT JOIN public.organization_memberships AS approver
                         ON approver.organization_id = approval.organization_id
                        AND approver.user_id = approval.approver_user_id
                       LEFT JOIN public.channel_bindings AS binding
                         ON binding.id = %s::uuid
                       LEFT JOIN public.channel_sessions AS session
                         ON session.id = %s::uuid
                       WHERE approval.id = %s
                         AND approval.organization_id = %s
                         AND approval.requester_user_id = %s
                         AND approval.action = %s
                         AND approval.record_ref IS NOT DISTINCT FROM %s
                         AND approval.intent_digest = %s""",
                    (
                        job.channel_binding_ref, job.channel_session_ref,
                        job.approval_ref, job.organization_ref, job.requester_ref,
                        job.action, job.record_ref, job.intent_digest,
                    ),
                )
                row = cur.fetchone()
        if row is None:
            return False
        (
            approval_status, approver_id, requester_role, requester_status,
            approver_role, approver_status, binding_id, binding_org, binding_user,
            binding_status, session_id, session_org, session_user, session_binding,
            session_status, session_expires, session_idle_expires,
        ) = row
        now = datetime.now(timezone.utc)
        if (
            str(binding_id) != job.channel_binding_ref
            or str(binding_org) != job.organization_ref
            or str(binding_user) != job.requester_ref
            or binding_status != "active"
            or str(session_id) != job.channel_session_ref
            or str(session_org) != job.organization_ref
            or str(session_user) != job.requester_ref
            or str(session_binding) != job.channel_binding_ref
            or session_status != "active"
            or session_expires is None
            or session_idle_expires is None
            or session_expires <= now
            or session_idle_expires <= now
            or approval_status != "consumed"
            or approver_id is None
            or str(approver_id) == job.requester_ref
            or requester_status != "active"
            or approver_status != "active"
            or job.action not in APPROVER_ROLES
            or requester_role is None
            or not can_perform(requester_role, job.action)
            or approver_role not in APPROVER_ROLES[job.action]
        ):
            return False
        if job.action in RECORD_SCOPED_ACTIONS:
            if job.record_ref is None or not callable(self._record_access):
                return False
            try:
                if self._record_access(job) is not True:
                    return False
            except Exception:
                return False
        return True
