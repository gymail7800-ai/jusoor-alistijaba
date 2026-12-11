from dataclasses import FrozenInstanceError

import pytest

from jusoor_ai_engine.humanitarian_governance import (
    Action,
    InMemoryAuditChain,
    Role,
    allowed_actions,
    is_allowed,
)


def test_case_worker_can_prepare_but_not_approve_or_dispatch():
    assert is_allowed(Role.CASE_WORKER, Action.UPDATE_PRE_REGISTRATION)
    assert is_allowed(Role.CASE_WORKER, Action.DRAFT_REFERRAL)
    assert not is_allowed(Role.CASE_WORKER, Action.REVIEW_CASE)
    assert not is_allowed(Role.CASE_WORKER, Action.SEND_REFERRAL)
    assert not is_allowed(Role.CASE_WORKER, Action.DELIVER_ASSISTANCE)


def test_reviewer_can_review_but_cannot_send_or_deliver():
    assert is_allowed(Role.REVIEWER, Action.VERIFY_CASE)
    assert is_allowed(Role.REVIEWER, Action.REVIEW_ASSISTANCE)
    assert not is_allowed(Role.REVIEWER, Action.SEND_REFERRAL)
    assert not is_allowed(Role.REVIEWER, Action.DELIVER_ASSISTANCE)
    assert not is_allowed(Role.REVIEWER, Action.CLOSE_CASE)


def test_supervisor_does_not_gain_unbounded_administration():
    assert allowed_actions(Role.SUPERVISOR) == allowed_actions(Role.REVIEWER)
    assert not is_allowed(Role.SUPERVISOR, Action.MANAGE_USERS)


def test_auditor_can_see_audit_metadata_not_case_contents():
    assert is_allowed(Role.AUDITOR, Action.VIEW_AUDIT_METADATA)
    assert not is_allowed(Role.AUDITOR, Action.VIEW_CASE)
    assert not is_allowed(Role.AUDITOR, Action.UPDATE_PRE_REGISTRATION)


def test_audit_chain_is_immutable_and_links_events():
    chain = InMemoryAuditChain()
    first = chain.append(
        actor_id="TEST-USER-01",
        actor_role=Role.CASE_WORKER,
        action=Action.DRAFT_REFERRAL,
        synthetic_case_id="SYN-CASE-001",
        reason_code="DRAFT_CREATED",
    )
    second = chain.append(
        actor_id="TEST-REVIEWER-01",
        actor_role=Role.REVIEWER,
        action=Action.REVIEW_REFERRAL,
        synthetic_case_id="SYN-CASE-001",
        reason_code="REVIEW_RECORDED",
    )
    assert first.sequence == 1
    assert second.sequence == 2
    assert second.previous_hash == first.event_hash
    assert len(chain.events) == 2
    with pytest.raises(FrozenInstanceError):
        first.reason_code = "CHANGED"
    with pytest.raises(AttributeError):
        chain.events.clear()


def test_audit_chain_rejects_real_case_identifiers_and_forbidden_actions():
    chain = InMemoryAuditChain()
    with pytest.raises(ValueError):
        chain.append(
            actor_id="TEST-USER-01",
            actor_role=Role.CASE_WORKER,
            action=Action.DRAFT_REFERRAL,
            synthetic_case_id="REAL-PERSON-001",
            reason_code="DRAFT_CREATED",
        )
    with pytest.raises(PermissionError):
        chain.append(
            actor_id="TEST-REVIEWER-01",
            actor_role=Role.REVIEWER,
            action=Action.SEND_REFERRAL,
            synthetic_case_id="SYN-CASE-001",
            reason_code="DISPATCH_ATTEMPT",
        )
