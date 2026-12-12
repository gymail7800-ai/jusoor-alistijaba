import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.registration_api import create_remote_registration_router


def b64(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


class Repository:
    def __init__(self):
        self.calls = []

    def create_or_get_encrypted(self, *, idempotency_key, envelope):
        self.calls.append((idempotency_key, envelope))
        return "REG-2026-0001"


class Guard:
    def __init__(self, allowed=True, broken=False):
        self.allowed = allowed
        self.broken = broken
        self.calls = []

    def allow(self, client_key):
        self.calls.append(client_key)
        if self.broken:
            raise RuntimeError("private limiter configuration")
        return self.allowed


def valid_payload(**overrides):
    payload = {
        "idempotency_key": "idem_key_123456789",
        "envelope": {
            "schema_version": 1,
            "algorithm": "A256GCM",
            "key_id": "registration-key-v1",
            "nonce_b64": b64(b"0123456789ab"),
            "ciphertext_b64": b64(b"x" * 64),
        },
    }
    payload.update(overrides)
    return payload


def client(repository=None, guard=None):
    repo = repository or Repository()
    limiter = guard or Guard()
    app = FastAPI()
    app.include_router(create_remote_registration_router(
        repository=repo, abuse_guard=limiter
    ))
    return TestClient(app), repo, limiter


def test_accepts_only_encrypted_envelope_and_returns_reference():
    http, repo, guard = client()
    response = http.post("/v1/remote-registrations", json=valid_payload())
    assert response.status_code == 202
    assert response.json() == {
        "registration_ref": "REG-2026-0001", "status": "received"
    }
    assert len(repo.calls) == 1
    assert repo.calls[0][1]["algorithm"] == "A256GCM"
    assert len(guard.calls) == 1


def test_plaintext_personal_fields_and_unknown_fields_are_rejected():
    http, repo, _ = client()
    payload = valid_payload()
    payload["name"] = "Synthetic Person"
    response = http.post("/v1/remote-registrations", json=payload)
    assert response.status_code == 422
    assert repo.calls == []


def test_rejects_invalid_nonce_ciphertext_and_algorithm():
    http, repo, _ = client()
    for change in (
        {"nonce_b64": b64(b"short")},
        {"ciphertext_b64": b64(b"too-short")},
        {"algorithm": "none"},
    ):
        payload = valid_payload()
        payload["envelope"].update(change)
        response = http.post("/v1/remote-registrations", json=payload)
        assert response.status_code == 422
    assert repo.calls == []


def test_rate_limit_blocks_before_persistence():
    http, repo, guard = client(guard=Guard(allowed=False))
    response = http.post("/v1/remote-registrations", json=valid_payload())
    assert response.status_code == 429
    assert repo.calls == []


def test_guard_failure_fails_closed_without_leaking_details():
    http, repo, _ = client(guard=Guard(broken=True))
    response = http.post("/v1/remote-registrations", json=valid_payload())
    assert response.status_code == 503
    assert "private limiter" not in response.text
    assert repo.calls == []


def test_repository_failure_is_generic_and_does_not_leak_secrets():
    class BrokenRepository:
        def create_or_get_encrypted(self, **kwargs):
            raise RuntimeError("database password")

    http, _, _ = client(repository=BrokenRepository())
    response = http.post("/v1/remote-registrations", json=valid_payload())
    assert response.status_code == 503
    assert "database password" not in response.text


def test_idempotency_key_is_required_and_strict():
    http, repo, _ = client()
    payload = valid_payload(idempotency_key="short")
    response = http.post("/v1/remote-registrations", json=payload)
    assert response.status_code == 422
    assert repo.calls == []
