import pytest
from pydantic import ValidationError

from jusoor_ai_engine.bytechef_mock import (
    ByteChefMockRequest,
    simulate_workflow,
)


def request(**overrides):
    values = {
        "case_ref": "SYN-DEMO-001",
        "category": "water",
        "urgency": "high",
        "source_channel": "platform",
        "idempotency_key": "demo-run-0001",
    }
    values.update(overrides)
    return ByteChefMockRequest(**values)


def test_routes_synthetic_water_case_to_field_planning():
    result = simulate_workflow(request())
    assert result.case_ref == "SYN-DEMO-001"
    assert result.route == "field_planning"
    assert result.priority == 3
    assert result.reason_code == "water:high"


def test_result_is_always_a_draft_and_never_performs_side_effects():
    result = simulate_workflow(request(urgency="critical"))
    assert result.status == "awaiting_human_review"
    assert result.requires_human_approval is True
    assert result.outbound_calls is False
    assert result.database_writes is False
    assert result.beneficiary_decision == "not_made"


def test_category_routes_are_deterministic():
    assert simulate_workflow(request(category="data")).route == "intake_review"
    assert simulate_workflow(request(category="other")).route == "humanitarian_reviewer"
    assert simulate_workflow(request(category="shelter")).route == "field_planning"


def test_explicit_non_default_route_is_preserved():
    result = simulate_workflow(request(category="data", requested_route="field_planning"))
    assert result.route == "field_planning"


@pytest.mark.parametrize("case_ref", ["REAL-001", "SYN-A", "syn-demo-001", "SYN-" + "A" * 50])
def test_rejects_non_synthetic_or_malformed_case_reference(case_ref):
    with pytest.raises(ValidationError):
        request(case_ref=case_ref)


def test_rejects_unknown_fields_and_unsupported_categories():
    with pytest.raises(ValidationError):
        request(category="medical")
    with pytest.raises(ValidationError):
        request(unreviewed_payload="must-not-be-accepted")
