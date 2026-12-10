from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.channel_session_api import create_channel_session_router
from jusoor_ai_engine.channel_sessions import SessionError


class Verifier:
    def verify(self, token):
        if token == "owner-token":
            return SimpleNamespace(subject_ref="user-1")
        if token == "admin-token":
            return SimpleNamespace(subject_ref="admin-1")
        if token == "other-token":
            return SimpleNamespace(subject_ref="user-2")
        return None


class Repository:
    def __init__(self):
        self.calls = []
    def revoke(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["requester_ref"] == "user-2":
            raise SessionError("not owner")
        return SimpleNamespace(session_ref=kwargs["session_ref"], status="revoked")


def make_client():
    repository = Repository()
    app = FastAPI()
    app.include_router(create_channel_session_router(
        token_verifier=Verifier(), session_repository=repository
    ))
    return TestClient(app), repository


def test_owner_can_revoke_session():
    client, repository = make_client()
    response = client.delete(
        "/internal/channel-sessions/00000000-0000-4000-8000-000000000001?organization_ref=org-1",
        headers={"Authorization": "Bearer owner-token"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "revoked"
    assert repository.calls[0]["requester_ref"] == "user-1"


def test_invalid_token_is_rejected_without_repository_call():
    client, repository = make_client()
    response = client.delete(
        "/internal/channel-sessions/session-1?organization_ref=org-1",
        headers={"Authorization": "Bearer invalid"},
    )
    assert response.status_code == 401
    assert repository.calls == []


def test_other_member_gets_non_disclosing_not_found():
    client, repository = make_client()
    response = client.delete(
        "/internal/channel-sessions/session-1?organization_ref=org-1",
        headers={"Authorization": "Bearer other-token"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "channel_session_not_found"


def test_repository_failure_does_not_leak_backend_details():
    class BrokenRepository:
        def revoke(self, **kwargs):
            raise RuntimeError("private database details")
    app = FastAPI()
    app.include_router(create_channel_session_router(
        token_verifier=Verifier(), session_repository=BrokenRepository()
    ))
    response = TestClient(app).delete(
        "/internal/channel-sessions/session-1?organization_ref=org-1",
        headers={"Authorization": "Bearer owner-token"},
    )
    assert response.status_code == 503
    assert "private database details" not in response.text
