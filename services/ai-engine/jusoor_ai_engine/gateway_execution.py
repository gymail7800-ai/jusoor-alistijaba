"""Server-side multi-gate execution service for Jusoor V3.

This is an injected application boundary, not a mounted API or live dispatcher.
Identity, record scope, approval authority, and dispatch are server-only ports.
No client-supplied role, identity, approval flag, or data classification is trusted.
"""
from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .channel_sessions import AuthorizedChannelSession
from .approval_workflow import ApprovalExecution
from .authorization_policy import Action
from .gateway_policy import (
    DataClassification,
    RECORD_SCOPED_ACTIONS,
    GatewayAuthorizationRequest,
    GatewayDecision,
    TrustedPrincipal,
    authorize_gateway_request,
)


class ExecutionIntent(BaseModel):
    """Narrow intent selected by orchestration; never contains identity/approval."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    organization_ref: str = Field(min_length=3, max_length=120)
    action: Action
    record_ref: str | None = Field(default=None, min_length=3, max_length=120)


class ExecutionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    executed: bool
    reason: str
    decision: GatewayDecision
    output: Any = None
    execution_ref: str | None = None
    idempotency_key: str | None = None
    execution_status: str | None = None


class PrincipalResolver(Protocol):
    """Re-resolve current membership/role from trusted server-side storage."""
    def resolve_for_session(
        self, session: AuthorizedChannelSession
    ) -> TrustedPrincipal: ...


class RecordAccessVerifier(Protocol):
    """Verify assignment/ownership in the server-side record store."""
    def verify_access(
        self, principal: TrustedPrincipal, action: str, record_ref: str
    ) -> bool: ...


class DataClassificationResolver(Protocol):
    """Classify data from trusted server-side metadata, never from user text."""
    def classify_request(
        self, principal: TrustedPrincipal, action: str, record_ref: str | None
    ) -> DataClassification: ...


class HumanApprovalAuthority(Protocol):
    """Atomically consume one valid independent human approval.

    Implementations must bind approval to organization, action, record, and
    requester; require an active eligible approver distinct from requester;
    reject expired/revoked/replayed approvals; and consume once transactionally.
    """
    def enqueue_approved_execution(
        self, *, requester: TrustedPrincipal, organization_ref: str,
        action: str, record_ref: str | None, message_text: str,
        channel_session: AuthorizedChannelSession,
    ) -> ApprovalExecution | None: ...


class ActionDispatcher(Protocol):
    """Server-only action router; it must not accept arbitrary tool names."""
    def dispatch(
        self, *, principal: TrustedPrincipal, intent: GatewayAuthorizationRequest,
        message_text: str,
    ) -> Any: ...


class GatewayExecutionService:
    """Fail-closed policy + approval gate before any injected action dispatch."""

    def __init__(
        self, *, principal_resolver: PrincipalResolver,
        record_access: RecordAccessVerifier,
        data_classification: DataClassificationResolver,
        approvals: HumanApprovalAuthority,
        dispatcher: ActionDispatcher,
    ) -> None:
        self._principal_resolver = principal_resolver
        self._record_access = record_access
        self._data_classification = data_classification
        self._approvals = approvals
        self._dispatcher = dispatcher

    def execute(
        self, *, session: AuthorizedChannelSession,
        intent: ExecutionIntent, message_text: str,
    ) -> ExecutionResult:
        if not isinstance(session, AuthorizedChannelSession):
            return self._denied("invalid_authorized_session")
        if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 1000:
            return self._denied("invalid_message")
        try:
            principal = self._principal_resolver.resolve_for_session(session)
        except Exception:
            return self._denied("principal_resolution_failed")
        if not isinstance(principal, TrustedPrincipal):
            return self._denied("principal_resolution_failed")
        # A membership lookup cannot silently switch identity or organization.
        if (
            principal.subject_ref != session.subject_ref
            or principal.organization_ref != session.organization_ref
            or principal.membership_active is not True
            or principal.channel_binding_verified is not True
        ):
            return self._denied("session_principal_mismatch")

        try:
            classification = self._data_classification.classify_request(
                principal, intent.action, intent.record_ref
            )
            request = GatewayAuthorizationRequest(
                organization_ref=intent.organization_ref,
                action=intent.action,
                data_classification=classification,
                record_ref=intent.record_ref,
            )
        except Exception:
            return self._denied("invalid_execution_intent")

        if request.organization_ref != session.organization_ref:
            decision = authorize_gateway_request(principal, request)
            return ExecutionResult(
                executed=False, reason="organization_mismatch", decision=decision
            )

        record_verified = False
        if request.action in RECORD_SCOPED_ACTIONS:
            if request.record_ref is None:
                decision = authorize_gateway_request(principal, request)
                return ExecutionResult(
                    executed=False, reason=decision.reason, decision=decision
                )
            try:
                record_verified = self._record_access.verify_access(
                    principal, request.action, request.record_ref
                ) is True
            except Exception:
                record_verified = False

        # The policy is evaluated without trusting any caller-provided booleans.
        decision = authorize_gateway_request(
            principal, request, record_access_verified=record_verified,
            human_approval_verified=False,
        )
        if not decision.allowed and decision.reason != "human_approval_required":
            return ExecutionResult(
                executed=False, reason=decision.reason, decision=decision
            )

        if decision.requires_human_approval:
            if request.action not in {
                "submit_for_verification", "verify_gap", "approve_publication",
                "submit_funding_pledge", "submit_supplier_offer",
                "compare_supplier_offers", "record_delivery_evidence",
                "submit_delivery_for_review", "manage_members",
                "manage_system_settings",
            }:
                return ExecutionResult(
                    executed=False, reason="approval_policy_mismatch",
                    decision=decision,
                )
            try:
                receipt = self._approvals.enqueue_approved_execution(
                    requester=principal,
                    organization_ref=request.organization_ref,
                    action=request.action,
                    record_ref=request.record_ref,
                    message_text=message_text,
                    channel_session=session,
                )
            except Exception:
                receipt = None
            if receipt is None:
                return ExecutionResult(
                    executed=False, reason="human_approval_required",
                    decision=decision,
                )
            decision = authorize_gateway_request(
                principal, request, record_access_verified=record_verified,
                human_approval_verified=True,
            )
            if not decision.allowed:
                return ExecutionResult(
                    executed=False, reason=decision.reason, decision=decision
                )
            # Consequential actions are durably queued, never dispatched inline.
            result_reason = (
                "queued_for_execution"
                if receipt.status == "queued"
                else f"execution_{receipt.status}"
            )
            return ExecutionResult(
                executed=False, reason=result_reason, decision=decision,
                execution_ref=receipt.execution_ref,
                idempotency_key=receipt.idempotency_key,
                execution_status=receipt.status,
            )

        try:
            output = self._dispatcher.dispatch(
                principal=principal, intent=request, message_text=message_text
            )
        except Exception:
            return ExecutionResult(
                executed=False, reason="dispatch_failed", decision=decision
            )
        return ExecutionResult(
            executed=True, reason="executed", decision=decision, output=output
        )

    @staticmethod
    def _denied(reason: str) -> ExecutionResult:
        decision = GatewayDecision(
            allowed=False, reason="capability_denied",
            requires_human_approval=False,
        )
        return ExecutionResult(executed=False, reason=reason, decision=decision)
