import pytest

from jusoor_ai_engine.postgres_ai_task_queue_producer import PostgresAITaskQueueProducer

VALID = {
    "data_classification": "synthetic",
    "record_ref": "SYN-QUEUE-001",
    "department": "OPS-01",
    "action": "review_registration",
}


def test_queue_producer_accepts_only_synthetic_dispatch_contract():
    PostgresAITaskQueueProducer.validate_task(
        "jusoor.agent.dispatch", "synthetic-queue-key-001", VALID
    )


@pytest.mark.parametrize("payload", [
    {**VALID, "phone": "123"},
    {**VALID, "head_name": "Synthetic Person"},
    {**VALID, "notes": "free text"},
    {**VALID, "data_classification": "deidentified"},
    {**VALID, "record_ref": "BEN-123"},
])
def test_queue_producer_rejects_pii_or_non_synthetic_payloads(payload):
    with pytest.raises(ValueError):
        PostgresAITaskQueueProducer.validate_task(
            "jusoor.agent.dispatch", "synthetic-queue-key-001", payload
        )


def test_queue_producer_rejects_unknown_task_type_and_bad_key():
    with pytest.raises(ValueError):
        PostgresAITaskQueueProducer.validate_task("arbitrary.task", "synthetic-queue-key-001", VALID)
    with pytest.raises(ValueError):
        PostgresAITaskQueueProducer.validate_task("jusoor.agent.dispatch", "short", VALID)
