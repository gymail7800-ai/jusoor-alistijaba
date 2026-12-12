"""Durable PostgreSQL adapter for internal AI tasks.

This module is intentionally not mounted into the HTTP API or started as a
background service. A host must inject a dedicated server-only connection
factory that assumes the NOLOGIN jusoor_ai_task_worker role.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import re
from typing import Any
from uuid import UUID, uuid4


_ALLOWED_ERROR_CODES = frozenset({
    "worker_unavailable",
    "invalid_task",
    "provider_unavailable",
    "processing_timeout",
    "policy_blocked",
    "dependency_unavailable",
})
_WORKER_REF = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")


@dataclass(frozen=True)
class ClaimedAITask:
    task_id: UUID
    task_type: str
    payload: Mapping[str, Any]
    attempt_count: int
    lease_token: UUID
    worker_ref: str


class PostgresAITaskQueueRepository:
    """Atomic claim/complete/retry operations with lease-token fencing."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    @staticmethod
    def _validate_worker(worker_ref: str) -> None:
        if not isinstance(worker_ref, str) or not _WORKER_REF.fullmatch(worker_ref):
            raise ValueError("invalid worker_ref")

    @staticmethod
    def _validate_lease(lease_seconds: int) -> None:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
            raise ValueError("lease_seconds must be an integer")
        if not 5 <= lease_seconds <= 900:
            raise ValueError("lease_seconds must be between 5 and 900")

    def claim_one(
        self, worker_ref: str, *, lease_seconds: int = 60
    ) -> ClaimedAITask | None:
        self._validate_worker(worker_ref)
        self._validate_lease(lease_seconds)
        lease_token = uuid4()

        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                # Exhausted leases are terminalized before another claim is made.
                cur.execute(
                    """WITH expired AS (
                         SELECT id, attempt_count
                         FROM public.jusoor_ai_tasks
                         WHERE status='leased'
                           AND lease_expires_at <= clock_timestamp()
                           AND attempt_count >= max_attempts
                         FOR UPDATE SKIP LOCKED
                       ), dead AS (
                         UPDATE public.jusoor_ai_tasks AS task
                         SET status='dead_letter',
                             lease_owner=NULL, lease_token=NULL,
                             lease_expires_at=NULL,
                             last_error_code='processing_timeout',
                             finished_at=clock_timestamp(),
                             updated_at=clock_timestamp()
                         FROM expired
                         WHERE task.id=expired.id
                         RETURNING task.id, task.attempt_count
                       )
                       INSERT INTO public.jusoor_ai_task_events
                         (task_id,event_type,attempt_number,error_code)
                       SELECT id,'dead_lettered',attempt_count,'processing_timeout'
                       FROM dead""",
                )
                cur.execute(
                    """WITH candidate AS (
                         SELECT id
                         FROM public.jusoor_ai_tasks
                         WHERE attempt_count < max_attempts
                           AND (
                             (status IN ('queued','retry_wait')
                               AND available_at <= clock_timestamp())
                             OR
                             (status='leased'
                               AND lease_expires_at <= clock_timestamp())
                           )
                         ORDER BY available_at, created_at, id
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                       ), claimed AS (
                         UPDATE public.jusoor_ai_tasks AS task
                         SET status='leased',
                             attempt_count=task.attempt_count + 1,
                             lease_owner=%s,
                             lease_token=%s,
                             lease_expires_at=clock_timestamp() + (%s * interval '1 second'),
                             last_error_code=NULL,
                             updated_at=clock_timestamp()
                         FROM candidate
                         WHERE task.id=candidate.id
                         RETURNING task.id, task.task_type, task.payload,
                                   task.attempt_count, task.lease_token
                       ), logged AS (
                         INSERT INTO public.jusoor_ai_task_events
                           (task_id,event_type,attempt_number,worker_ref)
                         SELECT id,'leased',attempt_count,%s FROM claimed
                         RETURNING task_id
                       )
                       SELECT claimed.id, claimed.task_type, claimed.payload,
                              claimed.attempt_count, claimed.lease_token
                       FROM claimed JOIN logged ON logged.task_id=claimed.id""",
                    (worker_ref, lease_token, lease_seconds, worker_ref),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                return ClaimedAITask(
                    task_id=row[0],
                    task_type=row[1],
                    payload=row[2],
                    attempt_count=row[3],
                    lease_token=row[4],
                    worker_ref=worker_ref,
                )

    def complete(self, task_id: UUID, lease_token: UUID, worker_ref: str) -> bool:
        self._validate_worker(worker_ref)
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """WITH completed AS (
                         UPDATE public.jusoor_ai_tasks
                         SET status='succeeded',
                             lease_owner=NULL, lease_token=NULL,
                             lease_expires_at=NULL,
                             last_error_code=NULL,
                             finished_at=clock_timestamp(),
                             updated_at=clock_timestamp()
                         WHERE id=%s AND status='leased'
                           AND lease_token=%s AND lease_owner=%s
                           AND lease_expires_at > clock_timestamp()
                         RETURNING id, attempt_count
                       )
                       INSERT INTO public.jusoor_ai_task_events
                         (task_id,event_type,attempt_number,worker_ref)
                       SELECT id,'succeeded',attempt_count,%s FROM completed
                       RETURNING task_id""",
                    (task_id, lease_token, worker_ref, worker_ref),
                )
                return cur.fetchone() is not None

    def retry(
        self,
        task_id: UUID,
        lease_token: UUID,
        worker_ref: str,
        error_code: str,
        *,
        base_delay_seconds: int = 5,
    ) -> str | None:
        self._validate_worker(worker_ref)
        if error_code not in _ALLOWED_ERROR_CODES:
            raise ValueError("unsupported error code")
        if (
            isinstance(base_delay_seconds, bool)
            or not isinstance(base_delay_seconds, int)
            or not 1 <= base_delay_seconds <= 300
        ):
            raise ValueError("base_delay_seconds must be between 1 and 300")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """WITH changed AS (
                         UPDATE public.jusoor_ai_tasks
                         SET status=CASE
                               WHEN attempt_count >= max_attempts THEN 'dead_letter'
                               ELSE 'retry_wait' END,
                             available_at=CASE
                               WHEN attempt_count >= max_attempts THEN available_at
                               ELSE clock_timestamp()
                                 + (LEAST(%s * power(2, LEAST(attempt_count - 1, 12)), 3600)::integer * interval '1 second') END,
                             lease_owner=NULL, lease_token=NULL,
                             lease_expires_at=NULL,
                             last_error_code=%s,
                             finished_at=CASE
                               WHEN attempt_count >= max_attempts THEN clock_timestamp()
                               ELSE NULL END,
                             updated_at=clock_timestamp()
                         WHERE id=%s AND status='leased'
                           AND lease_token=%s AND lease_owner=%s
                           AND lease_expires_at > clock_timestamp()
                         RETURNING id, attempt_count, status
                       ), logged AS (
                         INSERT INTO public.jusoor_ai_task_events
                           (task_id,event_type,attempt_number,worker_ref,error_code)
                         SELECT id,
                           CASE WHEN status='dead_letter'
                             THEN 'dead_lettered' ELSE 'retry_scheduled' END,
                           attempt_count,%s,%s
                         FROM changed
                         RETURNING task_id
                       )
                       SELECT changed.status
                       FROM changed JOIN logged ON logged.task_id=changed.id""",
                    (
                        base_delay_seconds,
                        error_code,
                        task_id,
                        lease_token,
                        worker_ref,
                        worker_ref,
                        error_code,
                    ),
                )
                row = cur.fetchone()
                return row[0] if row else None

    def cancel(self, task_id: UUID) -> bool:
        """Cancel only work that has not been leased to a worker."""
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """WITH cancelled AS (
                         UPDATE public.jusoor_ai_tasks
                         SET status='cancelled',
                             finished_at=clock_timestamp(),
                             updated_at=clock_timestamp()
                         WHERE id=%s AND status IN ('queued','retry_wait')
                         RETURNING id, attempt_count
                       )
                       INSERT INTO public.jusoor_ai_task_events
                         (task_id,event_type,attempt_number)
                       SELECT id,'cancelled',attempt_count FROM cancelled
                       RETURNING task_id""",
                    (task_id,),
                )
                return cur.fetchone() is not None

    @staticmethod
    def retry_delay_seconds(attempt_count: int, *, base: int = 5) -> int:
        if isinstance(attempt_count, bool) or not isinstance(attempt_count, int) or attempt_count < 1:
            raise ValueError("attempt_count must be a positive integer")
        if isinstance(base, bool) or not isinstance(base, int) or not 1 <= base <= 300:
            raise ValueError("base must be between 1 and 300")
        return min(base * (2 ** min(attempt_count - 1, 12)), 3600)
