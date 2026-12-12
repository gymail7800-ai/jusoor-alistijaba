import os
from uuid import uuid4

import psycopg
import pytest

from jusoor_ai_engine.ai_task_worker import AITaskWorker, synthetic_dispatch_handler
from jusoor_ai_engine.postgres_ai_task_queue import PostgresAITaskQueueRepository
from jusoor_ai_engine.postgres_ai_task_queue_producer import PostgresAITaskQueueProducer


@pytest.fixture
def dsn():
    value = os.environ.get("JUSOOR_TEST_DSN")
    if not value:
        pytest.skip("JUSOOR_TEST_DSN is not configured")
    return value


def role_connection(dsn, role):
    conn = psycopg.connect(dsn)
    conn.execute(f"SET ROLE {role}")
    return conn


def test_producer_idempotency_and_synthetic_worker_round_trip(dsn):
    producer = PostgresAITaskQueueProducer(
        lambda: role_connection(dsn, "jusoor_ai_task_producer")
    )
    worker_repo = PostgresAITaskQueueRepository(
        lambda: role_connection(dsn, "jusoor_ai_task_worker")
    )
    key = f"synthetic-queue:{uuid4().hex}"
    payload = {
        "data_classification": "synthetic",
        "record_ref": "SYN-QUEUE-001",
        "department": "OPS-01",
        "action": "review_registration",
    }

    first = producer.enqueue("jusoor.agent.dispatch", key, payload)
    duplicate = producer.enqueue("jusoor.agent.dispatch", key, payload)
    assert first.created is True
    assert duplicate.created is False
    assert first.task_id == duplicate.task_id

    worker = AITaskWorker(
        worker_repo,
        {"jusoor.agent.dispatch": synthetic_dispatch_handler},
        worker_ref="integration-worker",
    )
    assert worker.process_one() == "completed"

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT status,result_ref FROM public.jusoor_ai_tasks WHERE id=%s",
            (first.task_id,),
        ).fetchone()
        events = conn.execute(
            "SELECT event_type FROM public.jusoor_ai_task_events WHERE task_id=%s ORDER BY id",
            (first.task_id,),
        ).fetchall()
    assert row[0] == "succeeded"
    assert row[1].startswith("sha256:")
    assert [event[0] for event in events] == ["enqueued", "leased", "succeeded"]
