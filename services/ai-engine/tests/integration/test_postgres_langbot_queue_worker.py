import asyncio
import os
import uuid

import psycopg
import pytest

from jusoor_ai_engine.postgres_langbot_queue_worker import (
    LangBotQueueWorker,
    PostgresLangBotQueueRepository,
)


@pytest.fixture
def dsn():
    value = os.environ.get("JUSOOR_TEST_DSN")
    if not value:
        pytest.skip("JUSOOR_TEST_DSN is not configured")
    return value


def worker_connection(dsn):
    conn = psycopg.connect(dsn)
    conn.execute("SET ROLE jusoor_langbot_worker")
    return conn


def clear_synthetic_queue(dsn):
    # This integration suite runs only against its disposable PostgreSQL service.
    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM public.langbot_inbound_events")


def insert_event(dsn, event_id):
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """INSERT INTO public.langbot_inbound_events
               (event_id, platform, bot_ref, actor_ref_hash, session_id,
                session_type, message_text)
               VALUES (%s, 'http_bot', 'bot-main-001', %s,
                       'session-worker-test', 'person', 'Synthetic worker event')""",
            (event_id, "a" * 64),
        )


def test_worker_claim_ack_and_column_scoped_role(dsn):
    clear_synthetic_queue(dsn)
    event_id = uuid.uuid4().hex + uuid.uuid4().hex
    insert_event(dsn, event_id)
    repo = PostgresLangBotQueueRepository(lambda: worker_connection(dsn))

    claimed = repo.claim_one("worker-token-1", lease_seconds=30, max_attempts=3)
    assert claimed is not None
    assert claimed.event_id == event_id
    assert claimed.attempts == 1
    assert claimed.actor_ref_hash == "a" * 64
    assert repo.acknowledge(event_id, "wrong-token") is False
    assert repo.acknowledge(event_id, "worker-token-1") is True
    assert repo.acknowledge(event_id, "worker-token-1") is False

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status, attempts, lease_owner, lease_expires_at FROM public.langbot_inbound_events WHERE event_id=%s",
            (event_id,),
        ).fetchone()
    assert row == ("processed", 1, None, None)


def test_worker_retries_are_bounded_and_handler_failure_is_generic(dsn):
    clear_synthetic_queue(dsn)
    event_id = uuid.uuid4().hex + uuid.uuid4().hex
    insert_event(dsn, event_id)
    repo = PostgresLangBotQueueRepository(lambda: worker_connection(dsn))
    worker = LangBotQueueWorker(repo, lease_seconds=30, max_attempts=2)

    async def failing_handler(_event):
        raise RuntimeError("must never be persisted")

    assert asyncio.run(worker.process_one("worker-token-a", failing_handler)) == "retry_scheduled"
    assert asyncio.run(worker.process_one("worker-token-b", failing_handler)) == "retry_scheduled"
    assert repo.claim_one("worker-token-c", max_attempts=2) is None

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status, attempts, last_error_code FROM public.langbot_inbound_events WHERE event_id=%s",
            (event_id,),
        ).fetchone()
    assert row == ("failed", 2, "upstream_unavailable")


def test_expired_lease_reclaim_invalidates_previous_worker(dsn):
    clear_synthetic_queue(dsn)
    event_id = uuid.uuid4().hex + uuid.uuid4().hex
    insert_event(dsn, event_id)
    repo = PostgresLangBotQueueRepository(lambda: worker_connection(dsn))

    first = repo.claim_one("old-worker", lease_seconds=30, max_attempts=3)
    assert first is not None and first.event_id == event_id
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """UPDATE public.langbot_inbound_events
               SET lease_expires_at=clock_timestamp() - interval '1 second'
               WHERE event_id=%s""",
            (event_id,),
        )

    second = repo.claim_one("new-worker", lease_seconds=30, max_attempts=3)
    assert second is not None and second.event_id == event_id
    assert second.attempts == 2
    assert repo.acknowledge(event_id, "old-worker") is False
    assert repo.acknowledge(event_id, "new-worker") is True
