import pytest

from jusoor_ai_engine.humanitarian_governance import Action, Role
from jusoor_ai_engine.server_authorization import (
    DenialCode,
    Membership,
    Principal,
    authorize_case_action,
    resolve_principal,
)


SUBJECT = "00000000-0000-4000-8000-000000000001"


class StubVerifier:
    def __init__(self, claims=None, error=False):
        self.claims = claims
        self.error = error

    def verify_bearer_token(self, token):
        if self.error:
            raise ValueError("sensitive verifier detail")
        return self.claims


class StubDirectory:
    def __init__(self, membership=None, error=False):
        self.membership = membership
        self.error = error
        self.lookups = []

    def get_active_membership(self, subject):
        self.lookups.append(subject)
        if self.error:
            raise RuntimeError("private database error")
        return self.membership


def test_missing_or_invalid_credentials_fail_closed():
    directory = StubDirectory(Membership("tenant-a", Role.REVIEWER))
    assert resolve_principal(None, StubVerifier({"sub": SUBJECT}), directory) is None
    assert resolve_principal("bad", StubVerifier(error=True), directory) is None
    assert resolve_principal("token", StubVerifier({"sub": "not-a-uuid"}), directory) is None


def test_membership_is_loaded_from_server_directory_not_jwt_claims():
    directory = StubDirectory(Membership("tenant-server", Role.REVIEWER))
    principal = resolve_principal(
        "verified-token",
        StubVerifier({
            "sub": SUBJECT,
            "tenant_id": "tenant-attacker",
            "role": "supervisor",
            "user_metadata": {"role": "supervisor"},
        }),
        directory,
    )
    assert principal == Principal(SUBJECT, "tenant-server", Role.REVIEWER)
    assert directory.lookups == [SUBJECT]


def test_unknown_or_inactive_membership_fails_closed():
    assert resolve_principal(
        "verified-token", StubVerifier({"sub": SUBJECT}), StubDirectory(None)
    ) is None
    assert resolve_principal(
        "verified-token",
        StubVerifier({"sub": SUBJECT}),
        StubDirectory(Membership("tenant-a", Role.REVIEWER, active=False)),
    ) is None


def test_directory_failure_fails_closed():
    assert resolve_principal(
        "verified-token",
        StubVerifier({"sub": SUBJECT}),
        StubDirectory(error=True),
    ) is None


def test_tenant_mismatch_blocks_object_access_even_when_role_allows_action():
    principal = Principal(SUBJECT, "tenant-a", Role.REVIEWER)
    decision = authorize_case_action(
        principal, action=Action.VIEW_CASE, resource_tenant_id="tenant-b"
    )
    assert not decision.allowed
    assert decision.code == DenialCode.TENANT_MISMATCH.value


def test_missing_resource_tenant_fails_closed():
    principal = Principal(SUBJECT, "tenant-a", Role.REVIEWER)
    decision = authorize_case_action(
        principal, action=Action.VIEW_CASE, resource_tenant_id=None
    )
    assert not decision.allowed
    assert decision.code == DenialCode.MISSING_RESOURCE_SCOPE.value


def test_role_policy_is_enforced_after_tenant_match():
    worker = Principal(SUBJECT, "tenant-a", Role.CASE_WORKER)
    denied = authorize_case_action(
        worker, action=Action.REVIEW_CASE, resource_tenant_id="tenant-a"
    )
    assert not denied.allowed
    assert denied.code == DenialCode.ACTION_NOT_PERMITTED.value


@pytest.mark.parametrize("role", list(Role))
def test_high_impact_actions_remain_denied_for_every_role(role):
    principal = Principal(SUBJECT, "tenant-a", role)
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
    auditor = Principal(SUBJECT, "tenant-a", Role.AUDITOR)
    assert authorize_case_action(
        auditor, action=Action.VIEW_AUDIT_METADATA, resource_tenant_id="tenant-a"
    ).allowed
    assert not authorize_case_action(
        auditor, action=Action.VIEW_CASE, resource_tenant_id="tenant-a"
    ).allowed
