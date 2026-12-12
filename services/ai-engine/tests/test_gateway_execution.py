from datetime import datetime, timedelta, timezone
from uuid import uuid4

from jusoor_ai_engine.channel_sessions import AuthorizedChannelSession
from jusoor_ai_engine.gateway_execution import (
    ExecutionIntent,
    GatewayExecutionService,
)
from jusoor_ai_engine.gateway_policy import TrustedPrincipal


NOW = datetime.now(timezone.utc)


def session(**overrides):
    values = {
        "session_ref": str(uuid4()),
        "organization_ref": "org-alpha",
        "subject_ref": "user-alpha",
        "binding_ref": str(uuid4()),
        "platform": "http_bot",
        "bot_ref": "bot-main",
        "created_at": NOW,
        "last_activity_at": NOW,
        "expires_at": NOW + timedelta(hours=2),
        "idle_expires_at": NOW + timedelta(minutes=20),
    }
    values.update(overrides)
    return AuthorizedChannelSession.model_validate(values)


def principal(**overrides):
    values = {
        "subject_ref": "user-alpha",
        "organization_ref": "org-alpha",
        "role": "field_agent",
        "authentication_method": "supabase_jwt",
        "membership_active": True,
        "channel_binding_verified": True,
    }
    values.update(overrides)
    return TrustedPrincipal.model_validate(values)


def intent(**overrides):
    values = {
        "organization_ref": "org-alpha",
        "action": "create_draft",
    }
    values.update(overrides)
    return ExecutionIntent.model_validate(values)


class PrincipalLookup:
    def __init__(self, result=None, error=False):
        self.result = result or principal()
        self.error = error
    def resolve_for_session(self, _session):
        if self.error:
            raise RuntimeError("private DB failure")
        return self.result


class RecordAccess:
    def __init__(self, allowed=True, error=False):
        self.allowed = allowed
        self.error = error
        self.calls = []
    def verify_access(self, principal, action, record_ref):
        self.calls.append((principal.subject_ref, action, record_ref))
        if self.error:
            raise RuntimeError("private record failure")
        return self.allowed


class Classifier:
    def __init__(self, classification="deidentified", error=False):
        self.classification = classification
        self.error = error
        self.calls = []
    def classify_request(self, principal, action, record_ref):
        self.calls.append((principal.subject_ref, action, record_ref))
        if self.error:
            raise RuntimeError("private classification failure")
        return self.classification


class Approvals:
    def __init__(self, allowed=True, error=False):
        self.allowed = allowed
        self.error = error
        self.calls = []
        self.status = "queued"
    def consume_approval(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise RuntimeError("private approval failure")
        return self.allowed

    def enqueue_approved_execution(self, **kwargs):
        from jusoor_ai_engine.approval_workflow import ApprovalExecution
        self.calls.append(kwargs)
        if self.error:
            raise RuntimeError("private approval failure")
        if not self.allowed:
            return None
        return ApprovalExecution(
            execution_ref="synthetic-execution-001",
            idempotency_key="approval:synthetic-approval-001",
            status=self.status,
        )


class Dispatcher:
    def __init__(self, error=False):
        self.error = error
        self.calls = []
    def dispatch(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise RuntimeError("private dispatcher failure")
        return {"draft_ref": "synthetic-draft-001"}


def service(*, principal_value=None, principal_error=False, record=True,
            classification="deidentified", classification_error=False,
            approval=True, approval_error=False, dispatch_error=False):
    records = RecordAccess(allowed=record)
    classifier = Classifier(classification, classification_error)
    approvals = Approvals(allowed=approval, error=approval_error)
    dispatcher = Dispatcher(error=dispatch_error)
    gateway = GatewayExecutionService(
        principal_resolver=PrincipalLookup(principal_value, principal_error),
        record_access=records,
        data_classification=classifier,
        approvals=approvals,
        dispatcher=dispatcher,
    )
    return gateway, records, approvals, dispatcher


def test_field_agent_can_dispatch_permitted_non_sensitive_draft_action():
    gateway, _, approvals, dispatcher = service()
    result = gateway.execute(
        session=session(), intent=intent(), message_text="Create a synthetic draft"
    )
    assert result.executed is True
    assert result.reason == "executed"
    assert result.output == {"draft_ref": "synthetic-draft-001"}
    assert len(dispatcher.calls) == 1
    assert approvals.calls == []


def test_identity_is_re_resolved_and_cannot_switch_subject_or_org():
    gateway, _, _, dispatcher = service(
        principal_value=principal(subject_ref="different-user")
    )
    result = gateway.execute(
        session=session(), intent=intent(), message_text="Create draft"
    )
    assert result.executed is False
    assert result.reason == "session_principal_mismatch"
    assert dispatcher.calls == []


def test_principal_resolution_failure_fails_closed():
    gateway, _, _, dispatcher = service(principal_error=True)
    result = gateway.execute(
        session=session(), intent=intent(), message_text="Create draft"
    )
    assert result.executed is False
    assert result.reason == "principal_resolution_failed"
    assert dispatcher.calls == []


def test_inactive_membership_is_rejected():
    gateway, _, _, dispatcher = service(
        principal_value=principal(membership_active=False)
    )
    result = gateway.execute(
        session=session(), intent=intent(), message_text="Create draft"
    )
    assert result.executed is False
    assert dispatcher.calls == []


def test_cross_organization_intent_is_rejected():
    gateway, _, _, dispatcher = service()
    result = gateway.execute(
        session=session(), intent=intent(organization_ref="org-bravo"),
        message_text="Create draft",
    )
    assert result.executed is False
    assert result.reason == "organization_mismatch"
    assert dispatcher.calls == []


def test_role_capability_denial_prevents_dispatch():
    gateway, _, _, dispatcher = service()
    result = gateway.execute(
        session=session(), intent=intent(action="approve_publication"),
        message_text="Approve it",
    )
    assert result.executed is False
    assert result.reason == "capability_denied"
    assert dispatcher.calls == []


def test_record_scoped_action_requires_server_verified_access():
    gateway, records, _, dispatcher = service(record=False)
    result = gateway.execute(
        session=session(),
        intent=intent(action="view_assigned_record", record_ref="case-001"),
        message_text="View this case",
    )
    assert result.executed is False
    assert result.reason == "record_access_not_verified"
    assert records.calls == [("user-alpha", "view_assigned_record", "case-001")]
    assert dispatcher.calls == []


def test_human_approval_is_consumed_and_action_is_queued_not_dispatched():
    gateway, _, approvals, dispatcher = service(approval=True)
    expected_session = session()
    result = gateway.execute(
        session=expected_session,
        intent=intent(action="submit_for_verification", record_ref="case-001"),
        message_text="Submit the synthetic draft",
    )
    assert result.executed is False
    assert result.reason == "queued_for_execution"
    assert result.execution_ref == "synthetic-execution-001"
    assert result.idempotency_key == "approval:synthetic-approval-001"
    assert result.execution_status == "queued"
    assert len(approvals.calls) == 1
    assert approvals.calls[0]["requester"].subject_ref == "user-alpha"
    assert approvals.calls[0]["channel_session"] == expected_session
    assert dispatcher.calls == []


def test_missing_or_failed_human_approval_prevents_dispatch():
    for gateway in (
        service(approval=False)[0],
        service(approval_error=True)[0],
    ):
        result = gateway.execute(
            session=session(),
            intent=intent(action="submit_for_verification", record_ref="case-001"),
            message_text="Submit the synthetic draft",
        )
        assert result.executed is False
        assert result.reason == "human_approval_required"
        assert gateway._dispatcher.calls == []


def test_ai_agent_cannot_receive_personal_data_or_business_write():
    gateway, _, _, dispatcher = service(
        principal_value=principal(role="ai_agent"),
        classification="personal",
    )
    result = gateway.execute(
        session=session(),
        intent=intent(action="submit_advisory_draft"),
        message_text="Summarize beneficiary details",
    )
    assert result.executed is False
    assert result.reason == "ai_data_scope_denied"
    assert dispatcher.calls == []


def test_ai_agent_cannot_inject_data_classification():
    from pydantic import ValidationError
    import pytest
    with pytest.raises(ValidationError):
        ExecutionIntent(
            organization_ref="org-alpha", action="submit_advisory_draft",
            data_classification="deidentified",
        )


def test_classification_failure_fails_closed_before_dispatch():
    gateway, _, _, dispatcher = service(classification_error=True)
    result = gateway.execute(
        session=session(), intent=intent(), message_text="Create draft"
    )
    assert result.executed is False
    assert result.reason == "invalid_execution_intent"
    assert dispatcher.calls == []


def test_invalid_message_and_dispatch_failure_are_handled_safely():
    gateway, _, _, dispatcher = service()
    invalid = gateway.execute(
        session=session(), intent=intent(), message_text="   "
    )
    assert invalid.executed is False
    assert invalid.reason == "invalid_message"
    assert dispatcher.calls == []

    failed_gateway, _, _, failed_dispatcher = service(dispatch_error=True)
    failed = failed_gateway.execute(
        session=session(), intent=intent(), message_text="Create draft"
    )
    assert failed.executed is False
    assert failed.reason == "dispatch_failed"
    assert "private dispatcher failure" not in str(failed)
    assert len(failed_dispatcher.calls) == 1


def test_sensitive_record_action_without_record_reference_is_denied():
    gateway, records, approvals, dispatcher = service()
    result = gateway.execute(
        session=session(),
        intent=intent(action="submit_for_verification"),
        message_text="Submit it",
    )
    assert result.executed is False
    assert result.reason == "record_scope_required"
    assert records.calls == []
    assert approvals.calls == []
    assert dispatcher.calls == []


def test_sensitive_record_action_requires_verified_record_access_before_approval():
    gateway, records, approvals, dispatcher = service(record=False, approval=True)
    result = gateway.execute(
        session=session(),
        intent=intent(action="submit_for_verification", record_ref="case-001"),
        message_text="Submit it",
    )
    assert result.executed is False
    assert result.reason == "record_access_not_verified"
    assert len(records.calls) == 1
    assert approvals.calls == []
    assert dispatcher.calls == []


def test_execution_intent_rejects_arbitrary_action_names():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ExecutionIntent(
            organization_ref="org-alpha", action="run_shell",
        )



def test_gateway_replay_reports_existing_execution_state_without_dispatch():
    gateway, _, approvals, dispatcher = service()
    approvals.status = "succeeded"
    result = gateway.execute(
        session=session(),
        intent=intent(action="submit_for_verification", record_ref="case-001"),
        message_text="Submit this verified case",
    )
    assert result.executed is False
    assert result.reason == "execution_succeeded"
    assert result.execution_status == "succeeded"
    assert dispatcher.calls == []
