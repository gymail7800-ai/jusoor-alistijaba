from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.execution_status_api import create_execution_status_router


class Verifier:
    def verify(self, token):
        if token == "valid":
            return SimpleNamespace(subject_ref="requester-1")
        return None


class Memberships:
    def list_for_subject(self, subject_ref):
        return [
            SimpleNamespace(
                subject_ref="requester-1", organization_ref="org-alpha",
                role="field_agent", active=True,
            )
        ] if subject_ref == "requester-1" else []


class StatusRepository:
    def __init__(self, status="queued", error=False):
        self.status = status
        self.error = error
        self.calls = []

    def get_for_requester(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise RuntimeError("private status backend error")
        if kwargs["execution_ref"] != "11111111-1111-4111-8111-111111111111":
            return None
        if kwargs["organization_ref"] != "org-alpha" or kwargs["requester_ref"] != "requester-1":
            return None
        return SimpleNamespace(
            execution_ref=kwargs["execution_ref"], status=self.status
        )


def make_client(repository):
    app = FastAPI()
    app.include_router(create_execution_status_router(
        token_verifier=Verifier(),
        memberships=Memberships(),
        status_repository=repository,
    ))
    return TestClient(app)


def test_requester_can_read_only_own_execution_status():
    repository = StatusRepository(status="processing")
    response = make_client(repository).get(
        "/internal/executions/11111111-1111-4111-8111-111111111111",
        params={"organization_ref": "org-alpha"},
        headers={"Authorization": "Bearer valid"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "execution_ref": "11111111-1111-4111-8111-111111111111",
        "status": "processing",
    }
    assert repository.calls[0]["requester_ref"] == "requester-1"


def test_invalid_token_is_rejected_before_status_lookup():
    repository = StatusRepository()
    response = make_client(repository).get(
        "/internal/executions/11111111-1111-4111-8111-111111111111",
        params={"organization_ref": "org-alpha"},
        headers={"Authorization": "Bearer forged"},
    )
    assert response.status_code == 401
    assert repository.calls == []


def test_other_requester_or_tenant_cannot_enumerate_execution_status():
    repository = StatusRepository()
    response = make_client(repository).get(
        "/internal/executions/11111111-1111-4111-8111-111111111111",
        params={"organization_ref": "org-other"},
        headers={"Authorization": "Bearer valid"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "approval_resource_not_found" or response.json()["detail"] == "execution_resource_not_found"
    assert repository.calls == []


def test_status_backend_failure_is_generic():
    repository = StatusRepository(error=True)
    response = make_client(repository).get(
        "/internal/executions/11111111-1111-4111-8111-111111111111",
        params={"organization_ref": "org-alpha"},
        headers={"Authorization": "Bearer valid"},
    )
    assert response.status_code == 503
    assert "private status backend error" not in response.text
