from types import SimpleNamespace
from uuid import UUID

from fastapi.testclient import TestClient

from jusoor_ai_engine import main
from jusoor_ai_engine.config import Settings

VALID_REQUEST = {
    "task_type": "jusoor.agent.dispatch",
    "idempotency_key": "synthetic-api-queue-001",
    "payload": {
        "data_classification": "synthetic",
        "record_ref": "SYN-QUEUE-001",
        "department": "OPS-01",
        "action": "review_registration",
    },
}


def test_queue_ingress_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(main, "settings", Settings())
    response = TestClient(main.app).post("/v1/internal/ai-tasks", json=VALID_REQUEST)
    assert response.status_code == 503


def test_queue_ingress_rejects_wrong_token(monkeypatch):
    monkeypatch.setattr(
        main, "settings",
        Settings(
            queue_ingress_enabled=True,
            queue_ingress_token="synthetic-private-token",
            queue_producer_dsn="postgresql://synthetic.invalid/db",
        ),
    )
    response = TestClient(main.app).post(
        "/v1/internal/ai-tasks",
        headers={"Authorization": "Bearer wrong-token"},
        json=VALID_REQUEST,
    )
    assert response.status_code == 401


def test_queue_ingress_accepts_only_authenticated_synthetic_contract(monkeypatch):
    monkeypatch.setattr(
        main, "settings",
        Settings(
            queue_ingress_enabled=True,
            queue_ingress_token="synthetic-private-token",
            queue_producer_dsn="postgresql://synthetic.invalid/db",
        ),
    )
    monkeypatch.setattr(
        main, "make_queue_connection_factory",
        lambda *args, **kwargs: "synthetic-connection-factory",
    )

    class FakeProducer:
        def __init__(self, connection_factory):
            assert connection_factory == "synthetic-connection-factory"

        def enqueue(self, task_type, idempotency_key, payload, *, max_attempts):
            assert task_type == VALID_REQUEST["task_type"]
            assert idempotency_key == VALID_REQUEST["idempotency_key"]
            assert payload["record_ref"] == "SYN-QUEUE-001"
            assert max_attempts == 5
            return SimpleNamespace(
                task_id=UUID("00000000-0000-0000-0000-000000000001"),
                status="queued",
                created=True,
            )

    monkeypatch.setattr(main, "PostgresAITaskQueueProducer", FakeProducer)
    response = TestClient(main.app).post(
        "/v1/internal/ai-tasks",
        headers={"Authorization": "Bearer synthetic-private-token"},
        json=VALID_REQUEST,
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert response.json()["created"] is True


def test_queue_ingress_rejects_pii_fields(monkeypatch):
    monkeypatch.setattr(
        main, "settings",
        Settings(
            queue_ingress_enabled=True,
            queue_ingress_token="synthetic-private-token",
            queue_producer_dsn="postgresql://synthetic.invalid/db",
        ),
    )
    request = {
        **VALID_REQUEST,
        "payload": {**VALID_REQUEST["payload"], "phone": "0000000000"},
    }
    response = TestClient(main.app).post(
        "/v1/internal/ai-tasks",
        headers={"Authorization": "Bearer synthetic-private-token"},
        json=request,
    )
    assert response.status_code == 422
