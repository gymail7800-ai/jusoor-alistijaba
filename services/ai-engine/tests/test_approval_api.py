from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.approval_api import create_approval_router
from jusoor_ai_engine.approval_workflow import ApprovalError


NOW = datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc)


class Verifier:
    def verify(self, token):
        subjects = {
            "requester-token": "requester-1",
            "reviewer-token": "reviewer-1",
            "inactive-token": "inactive-1",
            "outsider-token": "outsider-1",
        }
        subject = subjects.get(token)
        return SimpleNamespace(subject_ref=subject) if subject else None


class Memberships:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def list_for_subject(self, subject_ref):
        self.calls.append(subject_ref)
        return [item for item in self.records if item.subject_ref == subject_ref]


class ApprovalService:
    def __init__(self):
        self.calls = []
        self.fail = None

    def request(self, actor, action, record_ref, message_text):
        self.calls.append(("request", actor, action, record_ref, message_text))
        if self.fail:
            raise self.fail
        return SimpleNamespace(
            approval_ref="approval-123", status="pending",
            expires_at=NOW + timedelta(minutes=10),
        )

    def approve(self, approval_ref, actor):
        self.calls.append(("approve", approval_ref, actor))
        if self.fail:
            raise self.fail
        return SimpleNamespace(
            approval_ref=approval_ref, status="approved",
            expires_at=NOW + timedelta(minutes=10),
        )

    def reject(self, approval_ref, actor):
        self.calls.append(("reject", approval_ref, actor))
        if self.fail:
            raise self.fail
        return SimpleNamespace(
            approval_ref=approval_ref, status="rejected",
            expires_at=NOW + timedelta(minutes=10),
        )


def member(subject, role, *, org="org-alpha", active=True):
    return SimpleNamespace(
        subject_ref=subject, organization_ref=org, role=role, active=active
    )


def make_client(records):
    service = ApprovalService()
    memberships = Memberships(records)
    app = FastAPI()
    app.include_router(create_approval_router(
        token_verifier=Verifier(),
        memberships=memberships,
        approval_service=service,
    ))
    return TestClient(app), service, memberships


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def create_payload(**overrides):
    result = {
        "organization_ref": "org-alpha",
        "action": "submit_for_verification",
        "record_ref": "case-001",
        "message_text": "Submit the verified case",
    }
    result.update(overrides)
    return result


def test_active_requester_can_create_intent_bound_request():
    client, service, memberships = make_client([
        member("requester-1", "field_agent")
    ])
    response = client.post(
        "/internal/approvals", headers=auth("requester-token"),
        json=create_payload(),
    )
    assert response.status_code == 201
    assert response.json()["approval_ref"] == "approval-123"
    assert response.json()["status"] == "pending"
    assert service.calls[0][0] == "request"
    actor = service.calls[0][1]
    assert actor.subject_ref == "requester-1"
    assert actor.role == "field_agent"
    assert actor.membership_active is True
    assert service.calls[0][4] == "Submit the verified case"
    assert memberships.calls == ["requester-1"]


def test_client_cannot_supply_role_or_subject_or_extra_fields():
    client, service, _ = make_client([member("requester-1", "field_agent")])
    payload = create_payload(role="system_admin", subject_ref="attacker")
    response = client.post(
        "/internal/approvals", headers=auth("requester-token"), json=payload
    )
    assert response.status_code == 422
    assert service.calls == []


def test_invalid_jwt_is_rejected_before_membership_lookup():
    client, service, memberships = make_client([member("requester-1", "field_agent")])
    response = client.post(
        "/internal/approvals", headers=auth("forged-token"), json=create_payload()
    )
    assert response.status_code == 401
    assert memberships.calls == []
    assert service.calls == []


def test_inactive_or_wrong_organization_membership_fails_closed():
    for records in (
        [member("requester-1", "field_agent", active=False)],
        [member("requester-1", "field_agent", org="org-other")],
        [member("requester-1", "field_agent"), member("requester-1", "field_agent")],
    ):
        client, service, _ = make_client(records)
        response = client.post(
            "/internal/approvals", headers=auth("requester-token"),
            json=create_payload(),
        )
        assert response.status_code == 404
        assert service.calls == []


def test_server_resolved_role_is_passed_to_approval_service():
    client, service, _ = make_client([member("requester-1", "donor")])
    response = client.post(
        "/internal/approvals", headers=auth("requester-token"),
        json=create_payload(action="submit_funding_pledge", record_ref="pledge-001"),
    )
    assert response.status_code == 201
    assert service.calls[0][1].role == "donor"
    assert service.calls[0][2] == "submit_funding_pledge"


def test_malformed_action_and_empty_intent_are_rejected_by_schema():
    client, service, _ = make_client([member("requester-1", "field_agent")])
    bad_action = client.post(
        "/internal/approvals", headers=auth("requester-token"),
        json=create_payload(action="delete_everything"),
    )
    empty_text = client.post(
        "/internal/approvals", headers=auth("requester-token"),
        json=create_payload(message_text=""),
    )
    assert bad_action.status_code == 422
    assert empty_text.status_code == 422
    assert service.calls == []


def test_reviewer_can_approve_and_reject_through_server_resolved_role():
    client, service, _ = make_client([member("reviewer-1", "reviewer")])
    approve = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    reject = client.post(
        "/internal/approvals/approval-456/reject",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"
    assert [call[0] for call in service.calls] == ["approve", "reject"]
    assert service.calls[0][2].role == "reviewer"


def test_approval_errors_are_non_disclosing_and_backend_errors_are_generic():
    client, service, _ = make_client([member("reviewer-1", "reviewer")])
    service.fail = ApprovalError("cross organization approval does not exist")
    response = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert response.status_code == 404
    assert "cross organization" not in response.text

    service.fail = RuntimeError("database password or connection string")
    response = client.post(
        "/internal/approvals/approval-123/reject",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert response.status_code == 503
    assert "database password" not in response.text


def test_decision_requires_active_membership():
    client, service, _ = make_client([
        member("reviewer-1", "reviewer", active=False)
    ])
    response = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert response.status_code == 404
    assert service.calls == []


def test_decision_rejects_client_supplied_role():
    client, service, _ = make_client([member("reviewer-1", "reviewer")])
    response = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha", "role": "system_admin"},
    )
    assert response.status_code == 422
    assert service.calls == []


def test_missing_and_malformed_bearer_headers_are_rejected():
    client, service, memberships = make_client([
        member("requester-1", "field_agent")
    ])
    for headers in ({}, {"Authorization": "Basic requester-token"},
                    {"Authorization": "Bearer  requester-token"},
                    {"Authorization": "Bearer requester-token "}):
        response = client.post(
            "/internal/approvals", headers=headers, json=create_payload()
        )
        assert response.status_code == 401
    assert memberships.calls == []
    assert service.calls == []


def test_membership_backend_failure_returns_generic_unavailable():
    class BrokenMemberships:
        def list_for_subject(self, subject_ref):
            raise RuntimeError("database password must not escape")

    service = ApprovalService()
    app = FastAPI()
    app.include_router(create_approval_router(
        token_verifier=Verifier(),
        memberships=BrokenMemberships(),
        approval_service=service,
    ))
    response = TestClient(app).post(
        "/internal/approvals", headers=auth("requester-token"),
        json=create_payload(),
    )
    assert response.status_code == 503
    assert "database password" not in response.text
    assert service.calls == []


def test_self_approval_and_ineligible_approver_fail_closed_at_api_boundary():
    client, service, _ = make_client([
        member("requester-1", "field_agent"),
        member("reviewer-1", "reviewer"),
        member("inactive-1", "reviewer", active=False),
        member("outsider-1", "donor"),
    ])
    # The persistent service owns separation-of-duties and approval-state checks.
    # Model those denials at this HTTP boundary and assert no internal detail leaks.
    service.fail = ApprovalError("requester cannot approve own action")
    self_approval = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("requester-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert self_approval.status_code == 404
    assert "requester cannot approve" not in self_approval.text

    service.fail = ApprovalError("independent eligible approver required")
    ineligible = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("outsider-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert ineligible.status_code == 404
    assert "eligible approver" not in ineligible.text


def test_expired_consumed_or_replayed_decision_is_non_disclosing():
    client, service, _ = make_client([member("reviewer-1", "reviewer")])
    for internal_reason in (
        "approval request is expired",
        "approval request is already consumed",
        "approval request is no longer pending",
    ):
        service.fail = ApprovalError(internal_reason)
        response = client.post(
            "/internal/approvals/approval-123/approve",
            headers=auth("reviewer-token"),
            json={"organization_ref": "org-alpha"},
        )
        assert response.status_code == 404
        assert internal_reason not in response.text


def test_api_rejects_service_response_that_does_not_match_requested_decision():
    client, service, _ = make_client([member("reviewer-1", "reviewer")])
    service.approve = lambda approval_ref, actor: SimpleNamespace(
        approval_ref=approval_ref, status="pending",
        expires_at=NOW + timedelta(minutes=10),
    )
    response = client.post(
        "/internal/approvals/approval-123/approve",
        headers=auth("reviewer-token"),
        json={"organization_ref": "org-alpha"},
    )
    assert response.status_code == 404
