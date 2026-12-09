"""Least-privilege PostgreSQL queue worker for LangBot inbox events.

This adapter claims events with SKIP LOCKED and a bounded lease. It never
executes business actions; callers inject a handler behind a separate
authorization boundary. The connection factory must SET ROLE
jusoor_langbot_worker on a dedicated server-only login.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
import secrets
from dataclasses import dataclass
from typing import Any

from starlette.concurrency import run_in_threadpool


_ALLOWED_ERRORS = {
    "worker_unavailable",
    "invalid_event",
    "authorization_denied",
    "processing_timeout",
    "upstream_unavailable",
}


@dataclass(frozen=True)
class ClaimedLangBotEvent:
    event_id: str
    platform: str
    bot_ref: str
    actor_ref_hash: str
    session_id: str
    session_type: str
    message_text: str
    attempts: int
    lease_owner: str


class PostgresLangBotQueueRepository:
    """DB-API lease/ack/retry adapter with parameterized SQL only."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    def claim_one(
        self, lease_owner: str, *, lease_seconds: int = 60, max_attempts: int = 5
    ) -> ClaimedLangBotEvent | None:
        if not lease_owner or len(lease_owner) > 100:
            raise ValueError("invalid lease owner")
        if not 5 <= lease_seconds <= 900:
            raise ValueError("lease_seconds must be between 5 and 900")
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")

        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                # Expired jobs that exhausted their budget are terminalized first.
                cur.execute(
                    """UPDATE public.langbot_inbound_events
                       SET status='failed', last_error_code='processing_timeout',
                           lease_owner=NULL, lease_expires_at=NULL
                       WHERE status='processing'
                         AND lease_expires_at <= clock_timestamp()
                         AND attempts >= %s""",
                    (max_attempts,),
                )
                cur.execute(
                    """WITH candidate AS (
                         SELECT event_id
                         FROM public.langbot_inbound_events
                         WHERE attempts < %s
                           AND (
                             status IN ('queued', 'failed')
                             OR (status='processing'
                                 AND lease_expires_at <= clock_timestamp())
                           )
                         ORDER BY received_at, event_id
                         FOR UPDATE SKIP LOCKED
                         LIMIT 1
                       )
                       UPDATE public.langbot_inbound_events AS e
                       SET status='processing',
                           attempts=e.attempts + 1,
                           lease_owner=%s,
                           lease_expires_at=clock_timestamp() + (%s * interval '1 second'),
                           last_error_code=NULL
                       FROM candidate AS c
                       WHERE e.event_id=c.event_id
                       RETURNING e.event_id, e.platform, e.bot_ref,
                                 e.actor_ref_hash, e.session_id, e.session_type,
                                 e.message_text, e.attempts""",
                    (max_attempts, lease_owner, lease_seconds),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                return ClaimedLangBotEvent(*row, lease_owner=lease_owner)

    def acknowledge(self, event_id: str, lease_owner: str) -> bool:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.langbot_inbound_events
                       SET status='processed', processed_at=clock_timestamp(),
                           lease_owner=NULL, lease_expires_at=NULL,
                           last_error_code=NULL
                       WHERE event_id=%s AND status='processing' AND lease_owner=%s""",
                    (event_id, lease_owner),
                )
                return cur.rowcount == 1

    def retry(self, event_id: str, lease_owner: str, error_code: str) -> bool:
        if error_code not in _ALLOWED_ERRORS:
            raise ValueError("unsupported error code")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE public.langbot_inbound_events
                       SET status='failed', last_error_code=%s,
                           lease_owner=NULL, lease_expires_at=NULL
                       WHERE event_id=%s AND status='processing' AND lease_owner=%s""",
                    (error_code, event_id, lease_owner),
                )
                return cur.rowcount == 1


class LangBotQueueWorker:
    """Runs one claimed event through an injected, non-business handler."""

    def __init__(
        self,
        repository: PostgresLangBotQueueRepository,
        *,
        lease_seconds: int = 60,
        max_attempts: int = 5,
    ) -> None:
        self._repository = repository
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts

    async def process_one(
        self, handler: Callable[[ClaimedLangBotEvent], Awaitable[None]]
    ) -> str:
        # A fresh unpredictable lease token prevents stale-worker acknowledgements.
        lease_owner = secrets.token_hex(32)
        event = await run_in_threadpool(
            self._repository.claim_one,
            lease_owner,
            lease_seconds=self._lease_seconds,
            max_attempts=self._max_attempts,
        )
        if event is None:
            return "empty"
        try:
            await handler(event)
        except Exception:
            # Do not persist exception text or payloads; only a fixed safe code.
            changed = await run_in_threadpool(
                self._repository.retry,
                event.event_id,
                lease_owner,
                "upstream_unavailable",
            )
            return "retry_scheduled" if changed else "lease_lost"
        changed = await run_in_threadpool(
            self._repository.acknowledge, event.event_id, lease_owner
        )
        return "processed" if changed else "lease_lost"
