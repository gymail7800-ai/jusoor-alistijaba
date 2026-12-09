import pytest

from jusoor_ai_engine.authorization_policy import (
    ROLE_CAPABILITIES,
    can_perform,
)


@pytest.mark.parametrize(
    ("role", "action"),
    [
        ("system_admin", "manage_members"),
        ("field_agent", "create_draft"),
        ("reviewer", "verify_gap"),
        ("donor", "submit_funding_pledge"),
        ("procurement_officer", "compare_supplier_offers"),
        ("delivery_officer", "record_delivery_evidence"),
        ("independent_auditor", "read_audit_metadata"),
        ("ai_agent", "submit_advisory_draft"),
    ],
)
def test_each_role_has_its_limited_core_capability(role, action):
    assert can_perform(role, action)


def test_unknown_role_and_action_are_denied_by_default():
    assert can_perform("unknown_role", "create_draft") is False
    assert can_perform("reviewer", "unknown_action") is False


def test_field_agent_cannot_verify_or_publish_own_submission():
    assert can_perform("field_agent", "submit_for_verification")
    assert can_perform("field_agent", "verify_gap") is False
    assert can_perform("field_agent", "approve_publication") is False


def test_ai_agent_has_no_business_write_or_external_action_capability():
    capabilities = ROLE_CAPABILITIES["ai_agent"]
    assert capabilities == frozenset({
        "read_synthetic_or_deidentified_input",
        "submit_advisory_draft",
    })
    assert can_perform("ai_agent", "upload_evidence") is False
    assert can_perform("ai_agent", "submit_funding_pledge") is False
    assert can_perform("ai_agent", "submit_supplier_offer") is False


def test_auditor_is_read_only():
    capabilities = ROLE_CAPABILITIES["independent_auditor"]
    assert capabilities == frozenset({
        "read_audit_metadata",
        "read_authorized_reports",
    })
    assert can_perform("independent_auditor", "manage_system_settings") is False
    assert can_perform("independent_auditor", "verify_gap") is False


def test_admin_is_not_implicitly_granted_business_case_access():
    assert can_perform("system_admin", "manage_members")
    assert can_perform("system_admin", "view_assigned_record") is False
    assert can_perform("system_admin", "approve_publication") is False
