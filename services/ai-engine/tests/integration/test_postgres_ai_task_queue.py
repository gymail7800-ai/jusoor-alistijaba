import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from jusoor_ai_engine.postgres_ai_task_queue import PostgresAITaskQueueRepository


@pytest.fixture
def dsn():
    value = os.environ.get("JUSOOR_TEST_DSN")
    if not value:
        pytest.skip("JUSOOR_TEST_DSN is not configured")
    return value


def worker_connection(dsn):
    conn = psycopg.connect(dsn)
    conn.execute("SET ROLE jusoor_ai_task_worker")
    return conn


def insert_task(dsn, *, max_attempts=3):
    task_key = f"test-ai-queue:{uuid4().hex}"
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """INSERT INTO public.jusoor_ai_tasks
                 (task_type,idempotency_key,payload,max_attempts)
               VALUES ('test.synthetic',%s,%s,%s)
               RETURNING id""",
            (task_key, Jsonb({"fixture": "synthetic", "case_ref": "SYN-QUEUE-001"}), max_attempts),
        ).fetchone()
    return row[0]


def repo(dsn):
    return PostgresAITaskQueueRepository(lambda: worker_connection(dsn))


def test_claim_complete_and_lease_token_fencing(dsn):
    task_id = insert_task(dsn)
    queue = repo(dsn)

    claimed = queue.claim_one("worker-a")
    assert claimed is not None
    assert claimed.task_id == task_id
    assert claimed.payload["fixture"] == "synthetic"
    assert claimed.attempt_count == 1
    assert queue.complete(task_id, uuid4(), "worker-a") is False
    assert queue.complete(task_id, claimed.lease_token, "wrong-worker") is False
    assert queue.complete(task_id, claimed.lease_token, "worker-a") is True
    assert queue.complete(task_id, claimed.lease_token, "worker-a") is False

    with psycopg.connect(dsn) as conn:
        status = conn.execute(
            "SELECT status FROM public.jusoor_ai_tasks WHERE id=%s", (task_id,)
        ).fetchone()[0]
        events = conn.execute(
            "SELECT event_type FROM public.jusoor_ai_task_events WHERE task_id=%s ORDER BY id",
            (task_id,),
        ).fetchall()
    assert status == "succeeded"
    assert [event[0] for event in events] == ["leased", "succeeded"]


def test_expired_lease_reclaim_rejects_stale_worker(dsn):
    task_id = insert_task(dsn)
    queue = repo(dsn)
    first = queue.claim_one("worker-old")
    assert first is not None

    with psycopg.connect(dsn) as conn:
        conn.execute(
            """UPDATE public.jusoor_ai_tasks
               SET lease_expires_at=clock_timestamp()-interval '1 second'
               WHERE id=%s""",
            (task_id,),
        )

    assert queue.complete(task_id, first.lease_token, "worker-old") is False
    second = queue.claim_one("worker-new")
    assert second is not None
    assert second.task_id == task_id
    assert second.attempt_count == 2
    assert queue.complete(task_id, first.lease_token, "worker-old") is False
    assert queue.complete(task_id, second.lease_token, "worker-new") is True


def test_retry_backoff_and_dead_letter_are_bounded(dsn):
    task_id = insert_task(dsn, max_attempts=2)
    queue = repo(dsn)

    first = queue.claim_one("worker-retry")
    assert first is not None
    assert queue.retry(
        task_id, first.lease_token, "worker-retry", "provider_unavailable"
    ) == "retry_wait"

    with psycopg.connect(dsn) as conn:
        conn.execute(
            "UPDATE public.jusoor_ai_tasks SET available_at=clock_timestamp()-interval '1 second' WHERE id=%s",
            (task_id,),
        )

    second = queue.claim_one("worker-retry")
    assert second is not None and second.attempt_count == 2
    assert queue.retry(
        task_id, second.lease_token, "worker-retry", "provider_unavailable"
    ) == "dead_letter"

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status,attempt_count,last_error_code FROM public.jusoor_ai_tasks WHERE id=%s",
            (task_id,),
        ).fetchone()
        events = conn.execute(
            "SELECT event_type FROM public.jusoor_ai_task_events WHERE task_id=%s ORDER BY id",
            (task_id,),
        ).fetchall()
    assert row == ("dead_letter", 2, "provider_unavailable")
    assert [event[0] for event in events] == [
        "leased", "retry_scheduled", "leased", "dead_lettered"
    ]


def test_concurrent_workers_claim_distinct_tasks(dsn):
    first_id = insert_task(dsn)
    second_id = insert_task(dsn)
    queue = repo(dsn)

    def claim(worker_name):
        return queue.claim_one(worker_name)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, ["worker-concurrent-a", "worker-concurrent-b"]))

    claimed_ids = {item.task_id for item in results if item is not None}
    assert claimed_ids == {first_id, second_id}


def test_worker_validation_and_retry_delay():
    with pytest.raises(ValueError):
        PostgresAITaskQueueRepository._validate_worker("bad worker name")
    assert PostgresAITaskQueueRepository.retry_delay_seconds(1) == 5
    assert PostgresAITaskQueueRepository.retry_delay_seconds(4) == 40
    assert PostgresAITaskQueueRepository.retry_delay_seconds(1000) == 3600
    with pytest.raises(ValueError):
        PostgresAITaskQueueRepository.retry_delay_seconds(0)


def test_expired_final_lease_is_dead_lettered(dsn):
    task_id = insert_task(dsn, max_attempts=1)
    queue = repo(dsn)
    claimed = queue.claim_one("worker-last-attempt")
    assert claimed is not None and claimed.task_id == task_id

    with psycopg.connect(dsn) as conn:
        conn.execute(
            """UPDATE public.jusoor_ai_tasks
               SET lease_expires_at=clock_timestamp()-interval '1 second'
               WHERE id=%s""",
            (task_id,),
        )

    assert queue.claim_one("worker-after-limit") is None
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status,last_error_code FROM public.jusoor_ai_tasks WHERE id=%s",
            (task_id,),
        ).fetchone()
        events = conn.execute(
            "SELECT event_type FROM public.jusoor_ai_task_events WHERE task_id=%s ORDER BY id",
            (task_id,),
        ).fetchall()
    assert row == ("dead_letter", "processing_timeout")
    assert [event[0] for event in events] == ["leased", "dead_lettered"]
