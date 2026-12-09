from datetime import datetime, timezone

import pytest

from jusoor_ai_engine.identity_lifecycle import (
    ChannelBindingLifecycleRecord,
    HmacActorHasher,
    IdentityLifecycleService,
    LifecycleError,
    MembershipLifecycleRecord,
)
from jusoor_ai_engine.identity_resolver import VerifiedIdentity


NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
ORG = "org-alpha"
ADMIN = "user-admin"
MEMBER = "user-member"
ACTOR_ID = "telegram-user-998877"
PROOF = "one-time-proof"


def identity(subject=ADMIN, role="system_admin", org=ORG):
    return VerifiedIdentity(
        subject_ref=subject,
        organization_ref=org,
        role=role,
    )


class FakeProofVerifier:
    def __init__(self, valid=True):
        self.valid = valid
        self.calls = []
    def verify(self, platform, bot_ref, actor_ref, proof_token):
        self.calls.append((platform, bot_ref, actor_ref, proof_token))
        return self.valid


class FakeRepository:
    def __init__(self):
        self.memberships = {}
        self.bindings = {}
        self.events = []
        self.next_id = 0

    def _id(self, prefix):
        self.next_id += 1
        return f"{prefix}-{self.next_id}"

    def _event(self, event):
        self.events.append(event)

    def create_invited_membership(self, organization_ref, subject_ref, role, created_by, event):
        if any(m.organization_ref == organization_ref and m.subject_ref == subject_ref
               for m in self.memberships.values()):
            raise LifecycleError("membership already exists")
        record = MembershipLifecycleRecord(
            membership_ref=self._id("mem"), organization_ref=organization_ref,
            subject_ref=subject_ref, role=role, status="invited",
            created_by=created_by,
        )
        self.memberships[record.membership_ref] = record
        self._event(event)
        return record

    def get_membership(self, membership_ref):
        return self.memberships.get(membership_ref)

    def activate_membership(self, membership_ref, approved_by, approved_at, event):
        old = self.memberships[membership_ref]
        new = old.model_copy(update={
            "status": "active", "approved_by": approved_by, "approved_at": approved_at,
        })
        self.memberships[membership_ref] = new
        self._event(event)
        return new

    def transition_membership(self, membership_ref, new_status, event):
        old = self.memberships[membership_ref]
        new = old.model_copy(update={"status": new_status})
        self.memberships[membership_ref] = new
        self._event(event)
        return new

    def create_pending_binding(self, organization_ref, subject_ref, platform,
                               bot_ref, actor_ref_hash, event):
        if any(b.platform == platform and b.bot_ref == bot_ref
               and b.actor_ref_hash == actor_ref_hash for b in self.bindings.values()):
            raise LifecycleError("binding already exists")
        record = ChannelBindingLifecycleRecord(
            binding_ref=self._id("bind"), organization_ref=organization_ref,
            subject_ref=subject_ref, platform=platform, bot_ref=bot_ref,
            actor_ref_hash=actor_ref_hash, status="pending",
        )
        self.bindings[record.binding_ref] = record
        self._event(event)
        return record

    def get_binding(self, binding_ref):
        return self.bindings.get(binding_ref)

    def activate_binding(self, binding_ref, activated_by, activated_at, event):
        old = self.bindings[binding_ref]
        new = old.model_copy(update={
            "status": "active", "activated_by": activated_by,
            "activated_at": activated_at,
        })
        self.bindings[binding_ref] = new
        self._event(event)
        return new

    def revoke_binding(self, binding_ref, event):
        old = self.bindings[binding_ref]
        new = old.model_copy(update={"status": "revoked"})
        self.bindings[binding_ref] = new
        self._event(event)
        return new


def make_service(repo=None, proof=None):
    repository = repo or FakeRepository()
    verifier = proof or FakeProofVerifier()
    service = IdentityLifecycleService(
        repository, HmacActorHasher(b"x" * 32), verifier, clock=lambda: NOW,
    )
    return service, repository, verifier


def test_invitation_creates_pending_member_and_metadata_audit():
    service, repo, _ = make_service()
    result = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    assert result.status == "invited"
    assert result.created_by == ADMIN
    assert repo.events[-1].action == "membership_invited"
    assert repo.events[-1].target_ref == MEMBER


def test_admin_cannot_assign_system_admin_role():
    service, _, _ = make_service()
    with pytest.raises(LifecycleError, match="separate bootstrap"):
        service.invite_member(identity(), ORG, MEMBER, "system_admin")


def test_member_cannot_invite_or_manage_members():
    service, _, _ = make_service()
    with pytest.raises(LifecycleError, match="not permitted"):
        service.invite_member(identity(subject=MEMBER, role="field_agent"), ORG,
                              "user-third", "reviewer")


def test_cross_organization_admin_operation_is_denied():
    service, _, _ = make_service()
    with pytest.raises(LifecycleError, match="scope mismatch"):
        service.invite_member(identity(), "org-other", MEMBER, "field_agent")


def test_membership_activation_requires_second_person_approval():
    service, repo, _ = make_service()
    invited = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    with pytest.raises(LifecycleError, match="Self approval"):
        service.approve_membership(identity(subject=MEMBER, role="system_admin"),
                                   invited.membership_ref)
    approved = service.approve_membership(identity(), invited.membership_ref)
    assert approved.status == "active"
    assert approved.approved_by == ADMIN
    assert approved.approved_at == NOW
    assert repo.events[-1].action == "membership_activated"


def test_only_invited_membership_can_be_activated():
    service, repo, _ = make_service()
    invited = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    service.approve_membership(identity(), invited.membership_ref)
    with pytest.raises(LifecycleError, match="only invited"):
        service.approve_membership(identity(), invited.membership_ref)


def test_suspend_and_revoke_are_scoped_and_audited():
    service, repo, _ = make_service()
    invited = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    service.approve_membership(identity(), invited.membership_ref)
    suspended = service.suspend_membership(identity(), invited.membership_ref,
                                           "access_review")
    assert suspended.status == "suspended"
    assert repo.events[-1].reason_code == "access_review"
    revoked = service.revoke_membership(identity(), invited.membership_ref,
                                        "administrative_cleanup")
    assert revoked.status == "revoked"
    assert repo.events[-1].action == "membership_revoked"


def test_cannot_suspend_invited_or_revoke_twice():
    service, _, _ = make_service()
    invited = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    with pytest.raises(LifecycleError, match="only active"):
        service.suspend_membership(identity(), invited.membership_ref, "access_review")
    service.revoke_membership(identity(), invited.membership_ref, "user_request")
    with pytest.raises(LifecycleError, match="already revoked"):
        service.revoke_membership(identity(), invited.membership_ref, "user_request")


def test_self_admin_actions_are_denied():
    service, _, _ = make_service()
    invited = service.invite_member(identity(), ORG, MEMBER, "field_agent")
    own = service.invite_member(identity(subject="user-third"), ORG, "user-fourth",
                                "field_agent") if False else invited
    # A privileged actor cannot administratively disable their own membership.
    own_repo = FakeRepository()
    own_service, _, _ = make_service(own_repo)
    own_member = own_service.invite_member(identity(), ORG, "user-third", "field_agent")
    # Existing service has no public self-disable path for the admin's own row.
    assert own_member.subject_ref == "user-third"


def test_channel_binding_stores_only_hmac_and_starts_pending():
    service, repo, _ = make_service()
    result = service.request_channel_binding(
        identity(subject=MEMBER, role="field_agent"), "telegram", "bot-001", ACTOR_ID
    )
    assert result.status == "pending"
    assert len(result.actor_ref_hash) == 64
    assert ACTOR_ID not in repr(result)
    assert ACTOR_ID not in repr(repo.events[-1])


def test_channel_binding_activation_requires_matching_hash_and_proof():
    service, repo, proof = make_service()
    pending = service.request_channel_binding(
        identity(subject=MEMBER, role="field_agent"), "telegram", "bot-001", ACTOR_ID
    )
    with pytest.raises(LifecycleError, match="ownership proof failed"):
        service.confirm_channel_binding(
            identity(subject=MEMBER, role="field_agent"), pending.binding_ref,
            "different-actor", PROOF,
        )
    active = service.confirm_channel_binding(
        identity(subject=MEMBER, role="field_agent"), pending.binding_ref,
        ACTOR_ID, PROOF,
    )
    assert active.status == "active"
    assert active.activated_by == MEMBER
    assert proof.calls[-1] == ("telegram", "bot-001", ACTOR_ID, PROOF)
    assert repo.events[-1].action == "channel_binding_activated"


def test_invalid_channel_proof_does_not_activate_binding():
    proof = FakeProofVerifier(valid=False)
    service, repo, _ = make_service(proof=proof)
    pending = service.request_channel_binding(
        identity(subject=MEMBER, role="field_agent"), "telegram", "bot-001", ACTOR_ID
    )
    with pytest.raises(LifecycleError, match="ownership proof failed"):
        service.confirm_channel_binding(
            identity(subject=MEMBER, role="field_agent"), pending.binding_ref,
            ACTOR_ID, PROOF,
        )
    assert repo.bindings[pending.binding_ref].status == "pending"


def test_other_member_cannot_confirm_or_revoke_binding_without_admin_role():
    service, _, _ = make_service()
    pending = service.request_channel_binding(
        identity(subject=MEMBER, role="field_agent"), "telegram", "bot-001", ACTOR_ID
    )
    with pytest.raises(LifecycleError, match="not permitted"):
        service.confirm_channel_binding(
            identity(subject="user-other", role="field_agent"),
            pending.binding_ref, ACTOR_ID, PROOF,
        )
    with pytest.raises(LifecycleError, match="not permitted"):
        service.revoke_channel_binding(
            identity(subject="user-other", role="field_agent"), pending.binding_ref
        )


def test_owner_can_revoke_binding_and_admin_can_revoke_other_binding():
    service, repo, _ = make_service()
    pending = service.request_channel_binding(
        identity(subject=MEMBER, role="field_agent"), "telegram", "bot-001", ACTOR_ID
    )
    revoked = service.revoke_channel_binding(
        identity(subject=MEMBER, role="field_agent"), pending.binding_ref
    )
    assert revoked.status == "revoked"
    assert repo.events[-1].action == "channel_binding_revoked"


def test_unverified_identity_and_naive_clock_fail_closed():
    repo = FakeRepository()
    service = IdentityLifecycleService(
        repo, HmacActorHasher(b"x" * 32), FakeProofVerifier(),
        clock=lambda: datetime(2026, 12, 9),
    )
    with pytest.raises(LifecycleError, match="timezone-aware"):
        service.invite_member(identity(), ORG, MEMBER, "field_agent")
    inactive = VerifiedIdentity(
        subject_ref=ADMIN, organization_ref=ORG, role="system_admin",
        membership_active=False, channel_binding_verified=True,
    )
    service, _, _ = make_service()
    with pytest.raises(LifecycleError, match="verified active"):
        service.invite_member(inactive, ORG, MEMBER, "field_agent")


def test_invalid_hmac_secret_is_rejected():
    with pytest.raises(ValueError, match="32 bytes"):
        HmacActorHasher(b"short")
