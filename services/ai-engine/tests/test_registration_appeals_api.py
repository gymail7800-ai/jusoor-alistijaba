import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.registration_appeals_api import create_appeal_router


class Repo:
    def __init__(self): self.calls = []
    def append_appeal_event(self, **kwargs):
        self.calls.append(kwargs)
        return "APL-00000001"

class Guard:
    def __init__(self, allowed=True): self.allowed = allowed
    def allow(self, client_key): return self.allowed

def payload(**overrides):
    data = {
        "idempotency_key": "appeal_key_123456789",
        "kind": "correction",
        "encrypted_details": {
            "schema_version": 1, "algorithm": "A256GCM",
            "key_id": "registration-key-v1",
            "nonce_b64": base64.b64encode(b"0123456789ab").decode(),
            "ciphertext_b64": base64.b64encode(b"x" * 64).decode(),
        },
    }
    data.update(overrides)
    return data

def setup(repo=None, guard=None):
    repository = repo or Repo()
    limiter = guard or Guard()
    app = FastAPI()
    app.include_router(create_appeal_router(repository=repository, abuse_guard=limiter))
    return TestClient(app), repository

def test_encrypted_appeal_is_appended_and_receipt_returned():
    http, repo = setup()
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=payload())
    assert response.status_code == 202
    assert response.json() == {"appeal_ref": "APL-00000001", "status": "received"}
    assert repo.calls[0]["kind"] == "correction"
    assert repo.calls[0]["registration_ref"] == "REG-2026-0001"

def test_plaintext_correction_details_and_unknown_fields_are_rejected():
    http, repo = setup()
    data = payload()
    data["details"] = "My correct name is..."
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=data)
    assert response.status_code == 422
    assert repo.calls == []

def test_unknown_appeal_kind_is_rejected():
    http, repo = setup()
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=payload(kind="auto_approve"))
    assert response.status_code == 422
    assert repo.calls == []

def test_rate_limit_prevents_append():
    http, repo = setup(guard=Guard(allowed=False))
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=payload())
    assert response.status_code == 429
    assert repo.calls == []

def test_missing_registration_is_non_disclosing():
    class Missing:
        def append_appeal_event(self, **kwargs): raise LookupError("private lookup")
    http, _ = setup(repo=Missing())
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=payload())
    assert response.status_code == 404
    assert "private lookup" not in response.text

def test_repository_error_is_generic():
    class Broken:
        def append_appeal_event(self, **kwargs): raise RuntimeError("database secret")
    http, _ = setup(repo=Broken())
    response = http.post("/v1/remote-registrations/REG-2026-0001/appeals", json=payload())
    assert response.status_code == 503
    assert "database secret" not in response.text
