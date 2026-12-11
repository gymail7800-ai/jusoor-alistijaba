import pytest

from jusoor_ai_engine.humanitarian_governance import Action, Role
from jusoor_ai_engine.server_authorization import (
    DenialCode,
    Principal,
    authorize_case_action,
    resolve_principal,
)


class StubVerifier:
    def __init__(self, claims=None, error=False):
        self.claims = claims
        self.error = error

    def verify_bearer_token(self, token):
        if self.error:
            raise ValueError("sensitive verifier detail")
        return self.claims


def test_missing_or_invalid_credentials_fail_closed():
    claims = {"sub": "u", "tenant_id": "t", "role": "reviewer"}
    assert resolve_principal(None, StubVerifier(claims)) is None
    assert resolve_principal("bad", StubVerifier(error=True)) is None
    assert resolve_principal("token", StubVerifier({"sub": "u", "role": "reviewer"})) is None


@pytest.mark.parametrize("claims", [
    {"sub": "", "tenant_id": "tenant-a", "role": "reviewer"},
    {"sub": "user-1", "tenant_id": "", "role": "reviewer"},
    {"sub": "user-1", "tenant_id": "tenant-a", "role": "root"},
])
def test_malformed_or_unknown_identity_claims_are_rejected(claims):
    assert resolve_principal("verified-token", StubVerifier(claims)) is None


def test_identity_is_resolved_only_from_verifier_output():
    principal = resolve_principal(
        "opaque-token",
        StubVerifier({"sub": "user-1", "tenant_id": "tenant-a", "role": "reviewer"}),
    )
    assert principal == Principal("user-1", "tenant-a", Role.REVIEWER)


def test_tenant_mismatch_blocks_object_access_even_when_role_allows_action():
    principal = Principal("user-1", "tenant-a", Role.REVIEWER)
    decision = authorize_case_action(
        principal, action=Action.VIEW_CASE, resource_tenant_id="tenant-b"
    )
    assert not decision.allowed
    assert decision.code == DenialCode.TENANT_MISMATCH.value


def test_missing_resource_tenant_fails_closed():
    principal = Principal("user-1", "tenant-a", Role.REVIEWER)
    decision = authorize_case_action(
        principal, action=Action.VIEW_CASE, resource_tenant_id=None
    )
    assert not decision.allowed
    assert decision.code == DenialCode.MISSING_RESOURCE_SCOPE.value


def test_role_policy_is_enforced_after_tenant_match():
    worker = Principal("user-1", "tenant-a", Role.CASE_WORKER)
    denied = authorize_case_action(
        worker, action=Action.REVIEW_CASE, resource_tenant_id="tenant-a"
    )
    assert not denied.allowed
    assert denied.code == DenialCode.ACTION_NOT_PERMITTED.value


@pytest.mark.parametrize("role", list(Role))
def test_high_impact_actions_remain_denied_for_every_role(role):
    principal = Principal("user-1", "tenant-a", role)
    for action in (
        Action.SEND_REFERRAL,
        Action.APPROVE_OR_REJECT_ELIGIBILITY,
        Action.DELIVER_ASSISTANCE,
        Action.CLOSE_CASE,
        Action.MANAGE_USERS,
    ):
        decision = authorize_case_action(
            principal, action=action, resource_tenant_id="tenant-a"
        )
        assert not decision.allowed


def test_auditor_remains_metadata_only():
    auditor = Principal("auditor-1", "tenant-a", Role.AUDITOR)
    assert authorize_case_action(
        auditor, action=Action.VIEW_AUDIT_METADATA, resource_tenant_id="tenant-a"
    ).allowed
    assert not authorize_case_action(
        auditor, action=Action.VIEW_CASE, resource_tenant_id="tenant-a"
    ).allowed
