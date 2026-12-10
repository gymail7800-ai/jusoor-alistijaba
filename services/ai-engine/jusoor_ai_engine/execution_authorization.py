"""Fresh server-side authorization guard for queued approved actions."""
from __future__ import annotations

from collections.abc import Callable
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
        if not isinstance(job, ExecutionJob):
            return False
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT approval.status, approval.approver_user_id,
                              requester.role, requester.status,
                              approver.role, approver.status
                       FROM public.gateway_approval_requests AS approval
                       LEFT JOIN public.organization_memberships AS requester
                         ON requester.organization_id = approval.organization_id
                        AND requester.user_id = approval.requester_user_id
                       LEFT JOIN public.organization_memberships AS approver
                         ON approver.organization_id = approval.organization_id
                        AND approver.user_id = approval.approver_user_id
                       WHERE approval.id = %s
                         AND approval.organization_id = %s
                         AND approval.requester_user_id = %s
                         AND approval.action = %s
                         AND approval.record_ref IS NOT DISTINCT FROM %s
                         AND approval.intent_digest = %s""",
                    (
                        job.approval_ref, job.organization_ref, job.requester_ref,
                        job.action, job.record_ref, job.intent_digest,
                    ),
                )
                row = cur.fetchone()
        if row is None:
            return False
        approval_status, approver_id, requester_role, requester_status, approver_role, approver_status = row
        if (
            approval_status != "consumed"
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
