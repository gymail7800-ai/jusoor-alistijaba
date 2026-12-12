"""Durable PostgreSQL outbox worker primitives.

This module never loads credentials or chooses business handlers. A production
host must inject a handler that enforces the supplied idempotency key at the
external effect boundary. Ambiguous exceptions are recorded as unknown.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable
from uuid import uuid4
import re


_SAFE_CODE = re.compile(r"^[a-z0-9_]{1,64}$")


@dataclass(frozen=True)
class ExecutionJob:
    execution_ref: str
    approval_ref: str
    organization_ref: str
    requester_ref: str
    action: str
    record_ref: str | None
    intent_digest: str
    idempotency_key: str
    lease_token: str
    attempt_count: int
    channel_binding_ref: str | None = None
    channel_session_ref: str | None = None


@dataclass(frozen=True)
class ExecutionHandlerResult:
    succeeded: bool
    result_ref: str | None = None
    error_code: str | None = None


class PostgresExecutionOutboxWorker:
    """Claims and finalizes durable work using short database transactions."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    def claim_next(
        self, *, now: datetime, lease_seconds: int = 60,
    ) -> ExecutionJob | None:
        if not 5 <= lease_seconds <= 900:
            raise ValueError("lease_seconds must be between 5 and 900")
        token = str(uuid4())
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """WITH candidate AS (
                         SELECT id
                         FROM public.gateway_execution_outbox
                         WHERE status = 'queued'
                         ORDER BY created_at, id
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                       )
                       UPDATE public.gateway_execution_outbox AS item
                       SET status = 'processing',
                           attempt_count = item.attempt_count + 1,
                           lease_token = %s,
                           lease_expires_at = %s,
                           updated_at = %s
                       FROM candidate
                       WHERE item.id = candidate.id
                       RETURNING item.id, item.approval_id, item.organization_id,
                                 item.requester_user_id, item.action, item.record_ref,
                                 item.intent_digest, item.idempotency_key,
                                 item.lease_token, item.attempt_count,
                                 item.channel_binding_id, item.channel_session_id""",
                    (token, now + timedelta(seconds=lease_seconds), now),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                cur.execute(
                    """INSERT INTO public.gateway_execution_events
                       (execution_id, organization_id, event_type,
                        occurred_at, attempt_number)
                       VALUES (%s, %s, 'claimed', %s, %s)""",
                    (row[0], row[2], now, row[9]),
                )
                return ExecutionJob(
                    execution_ref=str(row[0]),
                    approval_ref=str(row[1]),
                    organization_ref=str(row[2]),
                    requester_ref=str(row[3]),
                    action=row[4],
                    record_ref=row[5],
                    intent_digest=row[6],
                    idempotency_key=row[7],
                    lease_token=str(row[8]),
                    attempt_count=row[9],
                    channel_binding_ref=str(row[10]) if row[10] is not None else None,
                    channel_session_ref=str(row[11]) if row[11] is not None else None,
                )

    def complete(
        self, job: ExecutionJob, *, now: datetime,
        result: ExecutionHandlerResult,
    ) -> bool:
        if not isinstance(job, ExecutionJob) or not isinstance(result, ExecutionHandlerResult):
            raise TypeError("job and result must be trusted worker values")
        if result.result_ref is not None and len(result.result_ref) > 160:
            raise ValueError("result_ref is too long")
        if result.error_code is not None and not _SAFE_CODE.fullmatch(result.error_code):
            raise ValueError("error_code must be a safe lowercase code")
        status = "succeeded" if result.succeeded else "failed"
        if result.succeeded and result.error_code is not None:
            raise ValueError("successful result cannot contain error_code")
        if result.succeeded and not result.result_ref:
            raise ValueError("successful result requires a durable result_ref")
        if not result.succeeded and not result.error_code:
            raise ValueError("definitive failure requires a safe error_code")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.gateway_execution_outbox
                       SET status = %s, lease_token = NULL, lease_expires_at = NULL,
                           result_ref = %s, error_code = %s,
                           updated_at = %s, finished_at = %s
                       WHERE id = %s AND status = 'processing'
                         AND lease_token = %s
                       RETURNING id, organization_id, attempt_count""",
                    (status, result.result_ref, result.error_code, now, now,
                     job.execution_ref, job.lease_token),
                )
                row = cur.fetchone()
                if row is None:
                    return False
                cur.execute(
                    """INSERT INTO public.gateway_execution_events
                       (execution_id, organization_id, event_type,
                        occurred_at, attempt_number, error_code)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (row[0], row[1], status, now, row[2], result.error_code),
                )
                return True

    def mark_expired_leases_unknown(self, *, now: datetime) -> int:
        """Never requeue expired leases: an external effect may have happened."""
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.gateway_execution_outbox
                       SET status = 'unknown', lease_token = NULL,
                           lease_expires_at = NULL,
                           error_code = 'lease_expired_outcome_unknown',
                           updated_at = %s, finished_at = %s
                       WHERE status = 'processing' AND lease_expires_at <= %s
                       RETURNING id, organization_id, attempt_count""",
                    (now, now, now),
                )
                rows = cur.fetchall()
                for execution_id, organization_id, attempts in rows:
                    cur.execute(
                        """INSERT INTO public.gateway_execution_events
                           (execution_id, organization_id, event_type,
                            occurred_at, attempt_number, error_code)
                           VALUES (%s, %s, 'unknown', %s, %s,
                                   'lease_expired_outcome_unknown')""",
                        (execution_id, organization_id, now, attempts),
                    )
                return len(rows)

    def process_one(
        self, handler: Callable[[ExecutionJob], ExecutionHandlerResult], *,
        authorize: Callable[[ExecutionJob], bool],
        now: datetime, lease_seconds: int = 60,
    ) -> str:
        """Run one handler only after a fresh server-side authorization check."""
        if not callable(authorize):
            raise TypeError("a server-side authorization guard is required")
        job = self.claim_next(now=now, lease_seconds=lease_seconds)
        if job is None:
            return "empty"
        try:
            authorized = authorize(job) is True
        except Exception:
            authorized = False
            denial_code = "authorization_check_failed"
        else:
            denial_code = "authorization_denied"
        if not authorized:
            try:
                recorded = self.complete(
                    job, now=now,
                    result=ExecutionHandlerResult(
                        succeeded=False, error_code=denial_code
                    ),
                )
            except Exception:
                self._mark_unknown(job, now=now)
                return "unknown"
            return "failed" if recorded else "stale"
        try:
            result = handler(job)
            if not isinstance(result, ExecutionHandlerResult):
                raise TypeError("handler returned an invalid result")
        except Exception:
            self._mark_unknown(job, now=now)
            return "unknown"
        try:
            completed = self.complete(job, now=now, result=result)
        except Exception:
            self._mark_unknown(job, now=now)
            return "unknown"
        return ("succeeded" if result.succeeded else "failed") if completed else "stale"


    def load_unknown(self, *, execution_ref: str) -> ExecutionJob | None:
        """Load minimal metadata for provider-side reconciliation only."""
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, approval_id, organization_id,
                              requester_user_id, action, record_ref,
                              intent_digest, idempotency_key, attempt_count,
                              channel_binding_id, channel_session_id
                       FROM public.gateway_execution_outbox
                       WHERE id = %s AND status = 'unknown'""",
                    (execution_ref,),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                return ExecutionJob(
                    execution_ref=str(row[0]), approval_ref=str(row[1]),
                    organization_ref=str(row[2]), requester_ref=str(row[3]),
                    action=row[4], record_ref=row[5], intent_digest=row[6],
                    idempotency_key=row[7], lease_token="reconciliation",
                    attempt_count=row[8],
                    channel_binding_ref=str(row[9]) if row[9] is not None else None,
                    channel_session_ref=str(row[10]) if row[10] is not None else None,
                )

    def reconcile_unknown(
        self, job: ExecutionJob, *, now: datetime,
        result: "ExecutionReconciliationResult",
    ) -> bool:
        """Resolve only provider-confirmed outcomes; never re-dispatch work.

        A provider's definitive absence is deliberately not enough to retry:
        the row remains unknown for explicit human review.
        """
        if not isinstance(job, ExecutionJob) or not isinstance(result, ExecutionReconciliationResult):
            raise TypeError("job and reconciliation result must be trusted values")
        if not isinstance(result.outcome, str):
            raise ValueError("reconciliation outcome must be a string")
        if result.outcome not in {"confirmed_succeeded", "confirmed_failed"}:
            return False
        if result.outcome == "confirmed_succeeded":
            if (
                not isinstance(result.result_ref, str)
                or not 1 <= len(result.result_ref) <= 160
                or result.error_code is not None
            ):
                raise ValueError("confirmed success requires a valid result_ref only")
            status = "succeeded"
        else:
            if (
                not isinstance(result.error_code, str)
                or not _SAFE_CODE.fullmatch(result.error_code)
                or result.result_ref is not None
            ):
                raise ValueError("confirmed failure requires a safe error_code only")
            status = "failed"
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.gateway_execution_outbox
                       SET status = %s, result_ref = %s, error_code = %s,
                           updated_at = %s, finished_at = %s
                       WHERE id = %s AND status = 'unknown'
                         AND idempotency_key = %s
                       RETURNING id, organization_id, attempt_count""",
                    (status, result.result_ref, result.error_code, now, now,
                     job.execution_ref, job.idempotency_key),
                )
                row = cur.fetchone()
                if row is None:
                    return False
                reconciliation_event = (
                    "reconciled_succeeded"
                    if status == "succeeded" else "reconciled_failed"
                )
                cur.execute(
                    """INSERT INTO public.gateway_execution_events
                       (execution_id, organization_id, event_type,
                        occurred_at, attempt_number, error_code)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (row[0], row[1], reconciliation_event, now, row[2],
                     result.error_code),
                )
                return True


    def _mark_unknown(self, job: ExecutionJob, *, now: datetime) -> bool:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.gateway_execution_outbox
                       SET status = 'unknown', lease_token = NULL,
                           lease_expires_at = NULL,
                           error_code = 'handler_outcome_unknown',
                           updated_at = %s, finished_at = %s
                       WHERE id = %s AND status = 'processing'
                         AND lease_token = %s
                       RETURNING id, organization_id, attempt_count""",
                    (now, now, job.execution_ref, job.lease_token),
                )
                row = cur.fetchone()
                if row is None:
                    return False
                cur.execute(
                    """INSERT INTO public.gateway_execution_events
                       (execution_id, organization_id, event_type,
                        occurred_at, attempt_number, error_code)
                       VALUES (%s, %s, 'unknown', %s, %s,
                               'handler_outcome_unknown')""",
                    (row[0], row[1], now, row[2]),
                )
                return True


@dataclass(frozen=True)
class ExecutionReconciliationResult:
    """Provider lookup evidence; 'not_found' never authorizes redispatch."""
    outcome: str
    result_ref: str | None = None
    error_code: str | None = None
