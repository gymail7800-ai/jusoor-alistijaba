from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from jusoor_ai_engine.approval_workflow import (
    ApprovalActor,
    ApprovalError,
    ApprovalRequest,
    HumanApprovalService,
)
from jusoor_ai_engine.postgres_approval_repository import HmacApprovalDigest


NOW = datetime(2026, 12, 9, 18, 0, tzinfo=timezone.utc)


def actor(subject, role="field_agent", organization="org-alpha"):
    return ApprovalActor(
        subject_ref=subject, organization_ref=organization,
        role=role, membership_active=True,
    )


class FakeRepository:
    def __init__(self):
        self.requests = []
        self.approvals = []
        self.consumed = []
    def create_request(self, **kwargs):
        item = ApprovalRequest(
            approval_ref=str(uuid4()),
            organization_ref=kwargs["requester"].organization_ref,
            requester_ref=kwargs["requester"].subject_ref,
            action=kwargs["action"], record_ref=kwargs["record_ref"],
            status="pending", expires_at=kwargs["expires_at"],
        )
        self.requests.append((kwargs, item))
        return item
    def approve_request(self, **kwargs):
        self.approvals.append(kwargs)
        return self.requests[0][1].model_copy(
            update={"status": "approved", "approver_ref": kwargs["approver"].subject_ref,
                    "approved_at": kwargs["now"]}
        )
    def reject_request(self, **kwargs):
        return self.requests[0][1].model_copy(update={"status": "rejected"})
    def consume_approval(self, **kwargs):
        self.consumed.append(kwargs)
        return True


def service():
    repo = FakeRepository()
    digest = HmacApprovalDigest(b"test-approval-key-material-32bytes")
    clock = lambda: NOW
    return HumanApprovalService(repo, digest, clock=clock), repo, digest


def test_request_is_bound_to_record_and_expires_in_ten_minutes():
    approval_service, repo, _ = service()
    result = approval_service.request(
        actor("field-user"), "submit_for_verification",
        "case-001", "Submit the verified draft",
    )
    assert result.status == "pending"
    assert result.expires_at == NOW + timedelta(minutes=10)
    assert repo.requests[0][0]["intent_digest"]


def test_requester_cannot_request_action_outside_role_capability():
    approval_service, repo, _ = service()
    with pytest.raises(ApprovalError):
        approval_service.request(actor("field-user"), "manage_members", None, "Manage")
    assert repo.requests == []


def test_record_bound_actions_require_record_reference():
    approval_service, repo, _ = service()
    with pytest.raises(ApprovalError):
        approval_service.request(
            actor("field-user"), "submit_for_verification", None, "Submit"
        )
    assert repo.requests == []


def test_invalid_and_inactive_actors_are_rejected():
    approval_service, repo, _ = service()
    with pytest.raises(ApprovalError):
        approval_service.request(
            actor("inactive").model_copy(update={"membership_active": False}),
            "submit_for_verification", "case-001", "Submit",
        )
    assert repo.requests == []


def test_hmac_digest_changes_with_exact_message_and_actor():
    _, _, digest = service()
    requester = actor("field-user")
    base = digest.digest(
        requester=requester, action="submit_for_verification",
        record_ref="case-001", message_text="Submit A",
    )
    assert base != digest.digest(
        requester=requester, action="submit_for_verification",
        record_ref="case-001", message_text="Submit B",
    )
    assert base != digest.digest(
        requester=actor("other-user"), action="submit_for_verification",
        record_ref="case-001", message_text="Submit A",
    )
    assert len(base) == 64


def test_short_digest_key_is_rejected():
    with pytest.raises(ValueError):
        HmacApprovalDigest(b"too-short")


def test_approval_and_rejection_delegate_to_repository_with_actor():
    approval_service, repo, _ = service()
    request = approval_service.request(
        actor("field-user"), "submit_for_verification",
        "case-001", "Submit",
    )
    approved = approval_service.approve(request.approval_ref, actor("reviewer", "reviewer"))
    rejected = approval_service.reject(request.approval_ref, actor("reviewer", "reviewer"))
    assert approved.status == "approved"
    assert rejected.status == "rejected"
    assert len(repo.approvals) == 1


def test_gateway_consumption_requires_matching_active_channel_principal():
    approval_service, repo, _ = service()
    from jusoor_ai_engine.gateway_policy import TrustedPrincipal

    principal = TrustedPrincipal(
        subject_ref="field-user", organization_ref="org-alpha",
        role="field_agent", authentication_method="supabase_jwt",
        membership_active=True, channel_binding_verified=True,
    )
    assert approval_service.consume_approval(
        requester=principal, organization_ref="org-alpha",
        action="submit_for_verification", record_ref="case-001",
        message_text="Submit",
    ) is True
    assert repo.consumed[0]["intent_digest"]
    assert approval_service.consume_approval(
        requester=principal, organization_ref="org-other",
        action="submit_for_verification", record_ref="case-001",
        message_text="Submit",
    ) is False
