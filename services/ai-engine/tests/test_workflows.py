from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from jusoor_ai_engine.workflows import (
    WorkItemContract,
    WorkflowAuditEventContract,
    validate_transition,
)


def test_work_item_accepts_minimal_queue_metadata():
    item = WorkItemContract(
        work_id=uuid4(),
        kind="evidence_review",
        record_ref="CASE-TEST-001",
    )
    assert item.status == "queued"
    assert item.attempt_count == 0
    assert item.created_at.tzinfo is not None


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("queued", "claimed"),
        ("claimed", "in_progress"),
        ("in_progress", "waiting_human"),
        ("in_progress", "completed"),
        ("failed", "queued"),
        ("waiting_human", "completed"),
    ],
)
def test_allowed_work_transitions(current, target):
    validate_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("queued", "completed"),
        ("completed", "queued"),
        ("cancelled", "in_progress"),
        ("claimed", "completed"),
        ("waiting_human", "in_progress"),
    ],
)
def test_disallowed_work_transitions(current, target):
    with pytest.raises(ValueError, match="Invalid work transition"):
        validate_transition(current, target)


def test_work_item_rejects_sensitive_or_unknown_fields():
    with pytest.raises(ValidationError):
        WorkItemContract(
            work_id=uuid4(),
            kind="ai_review",
            record_ref="CASE-TEST-002",
            beneficiary_phone="+967700000000",
        )


def test_audit_event_is_metadata_only_and_rejects_free_text():
    event = WorkflowAuditEventContract(
        event_id=uuid4(),
        work_id=uuid4(),
        event_type="work_claimed",
        actor_ref="reviewer-test",
        organization_ref="org-test",
        from_status="queued",
        to_status="claimed",
        occurred_at=datetime.now(timezone.utc),
    )
    assert event.to_status == "claimed"
    with pytest.raises(ValidationError):
        WorkflowAuditEventContract(
            event_id=uuid4(),
            work_id=uuid4(),
            event_type="work_claimed",
            actor_ref="reviewer-test",
            organization_ref="org-test",
            to_status="claimed",
            beneficiary_name="Synthetic Person",
        )
