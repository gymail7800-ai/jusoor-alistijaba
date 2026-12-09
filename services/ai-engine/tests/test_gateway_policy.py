import pytest
from pydantic import ValidationError

from jusoor_ai_engine.gateway_policy import (
    GatewayAuthorizationRequest,
    TrustedPrincipal,
    authorize_gateway_request,
)


def principal(**overrides):
    values = {
        "subject_ref": "user-ref-001",
        "organization_ref": "org-alpha",
        "role": "field_agent",
        "authentication_method": "supabase_jwt",
        "membership_active": True,
        "channel_binding_verified": True,
    }
    values.update(overrides)
    return TrustedPrincipal.model_validate(values)


def request(**overrides):
    values = {
        "organization_ref": "org-alpha",
        "action": "create_draft",
        "data_classification": "deidentified",
    }
    values.update(overrides)
    return GatewayAuthorizationRequest.model_validate(values)


def test_authorized_role_gets_decision_but_no_write_is_performed():
    decision = authorize_gateway_request(principal(), request())
    assert decision.allowed is True
    assert decision.reason == "allowed"
    assert decision.writes_performed is False
    assert decision.external_delivery_performed is False


def test_inactive_membership_is_denied():
    decision = authorize_gateway_request(
        principal(membership_active=False), request()
    )
    assert decision.allowed is False
    assert decision.reason == "inactive_membership"


def test_unbound_channel_is_denied():
    decision = authorize_gateway_request(
        principal(channel_binding_verified=False), request()
    )
    assert decision.allowed is False
    assert decision.reason == "channel_not_bound"


def test_cross_organization_request_is_denied():
    decision = authorize_gateway_request(
        principal(), request(organization_ref="org-bravo")
    )
    assert decision.allowed is False
    assert decision.reason == "organization_mismatch"


def test_field_agent_cannot_approve_publication():
    decision = authorize_gateway_request(
        principal(), request(action="approve_publication")
    )
    assert decision.allowed is False
    assert decision.reason == "capability_denied"


def test_ai_agent_is_limited_to_deidentified_advisory_input():
    ai = principal(role="ai_agent")
    allowed = authorize_gateway_request(
        ai,
        request(
            action="submit_advisory_draft",
            data_classification="deidentified",
        ),
    )
    denied = authorize_gateway_request(
        ai,
        request(
            action="submit_advisory_draft",
            data_classification="personal",
        ),
    )
    assert allowed.allowed is True
    assert denied.allowed is False
    assert denied.reason == "ai_data_scope_denied"


def test_ai_agent_cannot_request_any_business_write():
    decision = authorize_gateway_request(
        principal(role="ai_agent"),
        request(action="create_draft", data_classification="synthetic"),
    )
    assert decision.allowed is False


def test_record_access_requires_server_verified_assignment():
    req = request(action="view_assigned_record", record_ref="case-0001")
    denied = authorize_gateway_request(
        principal(), req, record_access_verified=True
    )
    allowed = authorize_gateway_request(
        principal(), req, record_access_verified=True
    )
    assert denied.allowed is False
    assert denied.reason == "record_access_not_verified"
    assert allowed.allowed is True


def test_missing_record_reference_is_denied():
    decision = authorize_gateway_request(
        principal(), request(action="upload_evidence")
    )
    assert decision.allowed is False
    assert decision.reason == "record_scope_required"


def test_sensitive_action_requires_verified_human_approval():
    req = request(action="submit_for_verification", record_ref="case-001")
    denied = authorize_gateway_request(principal(), req)
    allowed = authorize_gateway_request(
        principal(), req, record_access_verified=True,
        human_approval_verified=True
    )
    assert denied.allowed is False
    assert denied.reason == "human_approval_required"
    assert denied.requires_human_approval is True
    assert allowed.allowed is True


def test_client_cannot_inject_role_or_subject_into_request():
    with pytest.raises(ValidationError):
        request(role="system_admin", subject_ref="forged-user")


def test_trusted_principal_rejects_unknown_authentication_method():
    with pytest.raises(ValidationError):
        principal(authentication_method="password-from-client")


def test_unknown_role_or_action_are_rejected_by_contract():
    with pytest.raises(ValidationError):
        principal(role="superuser")
    with pytest.raises(ValidationError):
        request(action="delete_all")
