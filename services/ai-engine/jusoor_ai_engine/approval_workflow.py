"""Human approval workflow contracts for consequential Jusoor actions.

Actors must be constructed from verified JWT claims and a fresh server-side
membership lookup. This module contains no HTTP route or credential loading.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal, Protocol

from .channel_sessions import AuthorizedChannelSession

from pydantic import BaseModel, ConfigDict, Field

from .authorization_policy import Action, Role, can_perform
from .gateway_policy import HUMAN_APPROVAL_ACTIONS


APPROVER_ROLES: dict[str, frozenset[str]] = {
    "submit_for_verification": frozenset({"reviewer"}),
    "verify_gap": frozenset({"reviewer"}),
    "approve_publication": frozenset({"reviewer"}),
    "submit_funding_pledge": frozenset({"reviewer", "system_admin"}),
    "submit_supplier_offer": frozenset({"reviewer", "system_admin"}),
    "compare_supplier_offers": frozenset({"reviewer", "system_admin"}),
    "record_delivery_evidence": frozenset({"reviewer"}),
    "submit_delivery_for_review": frozenset({"reviewer"}),
    "manage_members": frozenset({"system_admin"}),
    "manage_system_settings": frozenset({"system_admin"}),
}


class ApprovalActor(BaseModel):
    """Trusted JWT subject plus server-resolved active membership."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    subject_ref: str = Field(min_length=3, max_length=120)
    organization_ref: str = Field(min_length=3, max_length=120)
    role: Role
    membership_active: bool


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    approval_ref: str
    organization_ref: str
    requester_ref: str
    action: Action
    record_ref: str | None
    status: Literal["pending", "approved", "rejected", "expired", "consumed", "revoked"]
    expires_at: datetime
    approver_ref: str | None = None
    approved_at: datetime | None = None
    consumed_at: datetime | None = None


class ApprovalExecution(BaseModel):
    """Durable queued execution receipt; contains no business payload."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    execution_ref: str = Field(min_length=3, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=160)
    status: Literal["queued", "processing", "succeeded", "failed", "unknown"]


class ApprovalError(ValueError):
    pass


class ApprovalRepository(Protocol):
    def create_request(
        self, *, requester: ApprovalActor, action: Action,
        record_ref: str | None, intent_digest: str, now: datetime,
        expires_at: datetime,
    ) -> ApprovalRequest: ...

    def approve_request(
        self, *, approval_ref: str, approver: ApprovalActor,
        now: datetime,
    ) -> ApprovalRequest: ...

    def reject_request(
        self, *, approval_ref: str, approver: ApprovalActor,
        now: datetime,
    ) -> ApprovalRequest: ...

    def consume_approval(
        self, *, requester: ApprovalActor, action: Action,
        record_ref: str | None, intent_digest: str, now: datetime,
    ) -> bool: ...

    def enqueue_approved_execution(
        self, *, requester: ApprovalActor, action: Action,
        record_ref: str | None, intent_digest: str, now: datetime,
        channel_session: AuthorizedChannelSession,
    ) -> ApprovalExecution | None: ...


class ApprovalDigest(Protocol):
    def digest(
        self, *, requester: ApprovalActor, action: Action,
        record_ref: str | None, message_text: str,
    ) -> str: ...


class HumanApprovalService:
    """Creates, approves and consumes one-time, intent-bound human approvals."""

    def __init__(
        self, repository: ApprovalRepository, digest: ApprovalDigest,
        *, clock,
    ) -> None:
        self._repository = repository
        self._digest = digest
        self._clock = clock

    def request(
        self, requester: ApprovalActor, action: Action,
        record_ref: str | None, message_text: str,
    ) -> ApprovalRequest:
        self._validate_actor(requester)
        if action not in HUMAN_APPROVAL_ACTIONS or not can_perform(requester.role, action):
            raise ApprovalError("requester is not authorized for this action")
        if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 1000:
            raise ApprovalError("invalid approval intent")
        if action in {
            "submit_for_verification", "verify_gap", "approve_publication",
            "submit_funding_pledge", "submit_supplier_offer",
            "compare_supplier_offers", "record_delivery_evidence",
            "submit_delivery_for_review",
        } and not record_ref:
            raise ApprovalError("record reference is required")
        now = self._clock()
        digest = self._digest.digest(
            requester=requester, action=action, record_ref=record_ref,
            message_text=message_text,
        )
        return self._repository.create_request(
            requester=requester, action=action, record_ref=record_ref,
            intent_digest=digest, now=now,
            expires_at=now + timedelta(minutes=10),
        )

    def approve(self, approval_ref: str, approver: ApprovalActor) -> ApprovalRequest:
        self._validate_actor(approver)
        if len(approval_ref) > 120:
            raise ApprovalError("invalid approval reference")
        return self._repository.approve_request(
            approval_ref=approval_ref, approver=approver, now=self._clock()
        )

    def reject(self, approval_ref: str, approver: ApprovalActor) -> ApprovalRequest:
        self._validate_actor(approver)
        if len(approval_ref) > 120:
            raise ApprovalError("invalid approval reference")
        return self._repository.reject_request(
            approval_ref=approval_ref, approver=approver, now=self._clock()
        )

    def consume_approval(
        self, *, requester, organization_ref: str, action: Action,
        record_ref: str | None, message_text: str,
    ) -> bool:
        # Gateway supplies a trusted principal resolved from the active session.
        if (
            getattr(requester, "subject_ref", None) is None
            or requester.organization_ref != organization_ref
            or requester.membership_active is not True
            or requester.channel_binding_verified is not True
        ):
            return False
        actor = ApprovalActor(
            subject_ref=requester.subject_ref,
            organization_ref=requester.organization_ref,
            role=requester.role,
            membership_active=requester.membership_active,
        )
        if action not in HUMAN_APPROVAL_ACTIONS or not can_perform(actor.role, action):
            return False
        digest = self._digest.digest(
            requester=actor, action=action, record_ref=record_ref,
            message_text=message_text,
        )
        return self._repository.consume_approval(
            requester=actor, action=action, record_ref=record_ref,
            intent_digest=digest, now=self._clock(),
            channel_session=channel_session,
        )

    def enqueue_approved_execution(
        self, *, requester, organization_ref: str, action: Action,
        record_ref: str | None, message_text: str,
        channel_session: AuthorizedChannelSession,
    ) -> ApprovalExecution | None:
        """Atomically consume an approval and create its durable outbox item."""
        if (
            not isinstance(channel_session, AuthorizedChannelSession)
            or getattr(requester, "subject_ref", None) is None
            or requester.organization_ref != organization_ref
            or requester.membership_active is not True
            or requester.channel_binding_verified is not True
            or channel_session.organization_ref != organization_ref
            or channel_session.subject_ref != requester.subject_ref
        ):
            return None
        actor = ApprovalActor(
            subject_ref=requester.subject_ref,
            organization_ref=requester.organization_ref,
            role=requester.role,
            membership_active=requester.membership_active,
        )
        if action not in HUMAN_APPROVAL_ACTIONS or not can_perform(actor.role, action):
            return None
        if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 1000:
            return None
        digest = self._digest.digest(
            requester=actor, action=action, record_ref=record_ref,
            message_text=message_text,
        )
        enqueue = getattr(self._repository, "enqueue_approved_execution", None)
        if not callable(enqueue):
            return None
        return enqueue(
            requester=actor, action=action, record_ref=record_ref,
            intent_digest=digest, now=self._clock(),
        )

    @staticmethod
    def _validate_actor(actor: ApprovalActor) -> None:
        if not isinstance(actor, ApprovalActor) or actor.membership_active is not True:
            raise ApprovalError("active verified membership required")
