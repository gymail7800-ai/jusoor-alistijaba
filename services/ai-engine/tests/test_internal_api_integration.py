from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from jusoor_ai_engine.internal_api_app import create_jusoor_internal_api_app


EXECUTION_REF = "11111111-1111-4111-8111-111111111111"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


class FakeVerifier:
    def verify(self, token):
        subjects = {
            "field-token": "field-user",
            "reviewer-token": "reviewer-user",
            "other-token": "other-user",
        }
        subject = subjects.get(token)
        return SimpleNamespace(subject_ref=subject) if subject else None


class FakeMemberships:
    def __init__(self):
        self.records = [
            SimpleNamespace(
                subject_ref="field-user", organization_ref="org-alpha",
                role="field_agent", active=True,
            ),
            SimpleNamespace(
                subject_ref="reviewer-user", organization_ref="org-alpha",
                role="reviewer", active=True,
            ),
            SimpleNamespace(
                subject_ref="other-user", organization_ref="org-beta",
                role="field_agent", active=True,
            ),
        ]
        self.fail = False
        self.calls = []

    def list_for_subject(self, subject_ref):
        self.calls.append(subject_ref)
        if self.fail:
            raise RuntimeError("synthetic membership backend failure")
        return [item for item in self.records if item.subject_ref == subject_ref]


class FakeApprovalService:
    def __init__(self):
        self.calls = []

    def request(self, actor, action, record_ref, message_text):
        self.calls.append((actor, action, record_ref, message_text))
        return SimpleNamespace(
            approval_ref="approval-synthetic-001",
            status="pending",
            expires_at=NOW + timedelta(minutes=10),
        )

    def approve(self, approval_ref, actor):
        self.calls.append((actor, "approve", approval_ref))
        return SimpleNamespace(
            approval_ref=approval_ref, status="approved",
            expires_at=NOW + timedelta(minutes=10),
        )

    def reject(self, approval_ref, actor):
        self.calls.append((actor, "reject", approval_ref))
        return SimpleNamespace(
            approval_ref=approval_ref, status="rejected",
            expires_at=NOW + timedelta(minutes=10),
        )


class FakeStatusRepository:
    def __init__(self):
        self.calls = []
        self.fail = False

    def get_for_requester(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("synthetic status repository failure")
        if (
            kwargs["execution_ref"] != EXECUTION_REF
            or kwargs["organization_ref"] != "org-alpha"
            or kwargs["requester_ref"] != "field-user"
        ):
            return None
        return SimpleNamespace(
            execution_ref=EXECUTION_REF, status="processing"
        )


def build_client():
    verifier = FakeVerifier()
    memberships = FakeMemberships()
    approvals = FakeApprovalService()
    statuses = FakeStatusRepository()
    app = create_jusoor_internal_api_app(
        token_verifier=verifier,
        memberships=memberships,
        approval_service=approvals,
        status_repository=statuses,
    )
    return TestClient(app), memberships, approvals, statuses


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_composed_app_exposes_approval_and_requester_status_routes():
    client, _, _, _ = build_client()
    approval = client.post(
        "/internal/approvals",
        headers=bearer("field-token"),
        json={
            "organization_ref": "org-alpha",
            "action": "submit_for_verification",
            "record_ref": "synthetic-case-001",
            "message_text": "Request synthetic review",
        },
    )
    status = client.get(
        f"/internal/executions/{EXECUTION_REF}",
        params={"organization_ref": "org-alpha"},
        headers=bearer("field-token"),
    )

    assert approval.status_code == 201
    assert approval.json()["status"] == "pending"
    assert status.status_code == 200
    assert status.json()["status"] == "processing"
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_approval_actor_role_is_resolved_from_membership_not_request_body():
    client, _, approvals, _ = build_client()
    response = client.post(
        "/internal/approvals",
        headers=bearer("field-token"),
        json={
            "organization_ref": "org-alpha",
            "action": "submit_for_verification",
            "record_ref": "synthetic-case-002",
            "message_text": "Request synthetic review",
            "role": "system_admin",
            "subject_ref": "attacker-controlled",
        },
    )

    assert response.status_code == 422
    assert approvals.calls == []


def test_invalid_token_is_denied_on_both_composed_routes():
    client, memberships, approvals, statuses = build_client()
    approval = client.post(
        "/internal/approvals",
        headers=bearer("forged"),
        json={
            "organization_ref": "org-alpha",
            "action": "submit_for_verification",
            "record_ref": "synthetic-case-003",
            "message_text": "Request synthetic review",
        },
    )
    status = client.get(
        f"/internal/executions/{EXECUTION_REF}",
        params={"organization_ref": "org-alpha"},
        headers=bearer("forged"),
    )

    assert approval.status_code == 401
    assert status.status_code == 401
    assert memberships.calls == []
    assert approvals.calls == []
    assert statuses.calls == []


def test_cross_tenant_status_request_is_not_disclosed():
    client, _, _, statuses = build_client()
    response = client.get(
        f"/internal/executions/{EXECUTION_REF}",
        params={"organization_ref": "org-beta"},
        headers=bearer("field-token"),
    )

    assert response.status_code == 404
    assert statuses.calls == []


def test_membership_backend_failure_fails_closed_for_approval_and_status():
    client, memberships, approvals, statuses = build_client()
    memberships.fail = True
    payload = {
        "organization_ref": "org-alpha",
        "action": "submit_for_verification",
        "record_ref": "synthetic-case-004",
        "message_text": "Request synthetic review",
    }
    approval = client.post(
        "/internal/approvals", headers=bearer("field-token"), json=payload
    )
    status = client.get(
        f"/internal/executions/{EXECUTION_REF}",
        params={"organization_ref": "org-alpha"},
        headers=bearer("field-token"),
    )

    assert approval.status_code == 503
    assert status.status_code == 503
    assert "synthetic membership backend failure" not in approval.text
    assert "synthetic membership backend failure" not in status.text
    assert approvals.calls == []
    assert statuses.calls == []


def test_status_backend_failure_is_generic_and_does_not_leak_details():
    client, _, _, statuses = build_client()
    statuses.fail = True
    response = client.get(
        f"/internal/executions/{EXECUTION_REF}",
        params={"organization_ref": "org-alpha"},
        headers=bearer("field-token"),
    )

    assert response.status_code == 503
    assert "synthetic status repository failure" not in response.text


def test_factory_rejects_missing_trusted_adapters():
    with pytest.raises(ValueError, match="trusted adapters"):
        create_jusoor_internal_api_app(
            token_verifier=object(),
            memberships=object(),
            approval_service=object(),
            status_repository=object(),
        )
