from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from jusoor_ai_engine.bytechef_mock import ByteChefMockRequest
from jusoor_ai_engine.bytechef_gateway_mock import (
    TrustedWorkflowContext,
    prepare_mock_dispatch,
)


def sample_request():
    return ByteChefMockRequest(
        case_ref="SYN-DEMO-002",
        category="shelter",
        urgency="normal",
        idempotency_key="mock-run-0002",
    )


def sample_context(**overrides):
    values = {
        "actor_ref": "actor-demo-01",
        "organization_ref": "org-demo-01",
        "role": "reviewer",
        "request_id": "request-0002",
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "identity_verified": True,
        "membership_active": True,
        "approval_verified": True,
        "approval_ref": "approval-demo-02",
    }
    values.update(overrides)
    return TrustedWorkflowContext(**values)


def test_prepares_only_a_local_non_dispatch_envelope():
    result = prepare_mock_dispatch(sample_request(), sample_context())
    assert result.status == "mock_prepared_not_sent"
    assert result.external_dispatch is False
    assert result.database_writes is False
    assert result.requires_human_review is True
    assert result.case_ref == "SYN-DEMO-002"


@pytest.mark.parametrize(
    "field,value",
    [
        ("identity_verified", False),
        ("membership_active", False),
        ("approval_verified", False),
    ],
)
def test_unverified_gate_is_rejected_by_strict_context_model(field, value):
    with pytest.raises(ValidationError):
        sample_context(**{field: value})


def test_non_reviewer_role_is_rejected():
    with pytest.raises(ValidationError):
        sample_context(role="field_agent")


def test_expired_context_is_denied():
    context = sample_context(
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
    )
    with pytest.raises(PermissionError, match="workflow_context_expired"):
        prepare_mock_dispatch(sample_request(), context)


def test_naive_clock_is_rejected():
    with pytest.raises(ValueError, match="timezone_aware_time_required"):
        prepare_mock_dispatch(
            sample_request(),
            sample_context(),
            now=datetime(2026, 12, 12, 12, 0, 0),
        )


def test_context_rejects_untrusted_extra_claims():
    with pytest.raises(ValidationError):
        sample_context(is_admin=True)
