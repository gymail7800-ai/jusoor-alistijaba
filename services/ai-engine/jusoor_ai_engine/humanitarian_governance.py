"""Design-only access policy and in-memory audit chain for synthetic humanitarian cases.

This module is not wired to production routes or persistent storage. It is a
testable policy specification for a future, independently reviewed backend.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Iterable


class Role(str, Enum):
    CASE_WORKER = "case_worker"
    REVIEWER = "reviewer"
    SUPERVISOR = "supervisor"
    AUDITOR = "auditor"


class Action(str, Enum):
    VIEW_CASE = "view_case"
    UPDATE_PRE_REGISTRATION = "update_pre_registration"
    RECORD_NEEDS_ASSESSMENT = "record_needs_assessment"
    VERIFY_CASE = "verify_case"
    REVIEW_CASE = "review_case"
    DRAFT_REFERRAL = "draft_referral"
    REVIEW_REFERRAL = "review_referral"
    PROPOSE_ASSISTANCE = "propose_assistance"
    REVIEW_ASSISTANCE = "review_assistance"
    VIEW_AUDIT_METADATA = "view_audit_metadata"
    SEND_REFERRAL = "send_referral"
    APPROVE_OR_REJECT_ELIGIBILITY = "approve_or_reject_eligibility"
    DELIVER_ASSISTANCE = "deliver_assistance"
    CLOSE_CASE = "close_case"
    MANAGE_USERS = "manage_users"


_ROLE_ACTIONS: dict[Role, frozenset[Action]] = {
    Role.CASE_WORKER: frozenset({
        Action.VIEW_CASE,
        Action.UPDATE_PRE_REGISTRATION,
        Action.RECORD_NEEDS_ASSESSMENT,
        Action.DRAFT_REFERRAL,
        Action.PROPOSE_ASSISTANCE,
    }),
    Role.REVIEWER: frozenset({
        Action.VIEW_CASE,
        Action.VERIFY_CASE,
        Action.REVIEW_CASE,
        Action.REVIEW_REFERRAL,
        Action.REVIEW_ASSISTANCE,
        Action.VIEW_AUDIT_METADATA,
    }),
    Role.SUPERVISOR: frozenset({
        Action.VIEW_CASE,
        Action.VERIFY_CASE,
        Action.REVIEW_CASE,
        Action.REVIEW_REFERRAL,
        Action.REVIEW_ASSISTANCE,
        Action.VIEW_AUDIT_METADATA,
    }),
    # Auditors receive metadata only, never case contents.
    Role.AUDITOR: frozenset({Action.VIEW_AUDIT_METADATA}),
}


def is_allowed(role: Role, action: Action) -> bool:
    """Return the least-privilege policy decision for a known role/action."""
    return action in _ROLE_ACTIONS[role]


def allowed_actions(role: Role) -> frozenset[Action]:
    return _ROLE_ACTIONS[role]


@dataclass(frozen=True, slots=True)
class AuditEvent:
    sequence: int
    occurred_at: str
    actor_id: str
    actor_role: Role
    action: Action
    synthetic_case_id: str
    reason_code: str
    previous_hash: str
    event_hash: str


class InMemoryAuditChain:
    """Append-only process-local audit demonstration; not durable or tamper-proof."""

    GENESIS = "0" * 64

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    @property
    def events(self) -> tuple[AuditEvent, ...]:
        return tuple(self._events)

    def append(
        self,
        *,
        actor_id: str,
        actor_role: Role,
        action: Action,
        synthetic_case_id: str,
        reason_code: str,
        occurred_at: datetime | None = None,
    ) -> AuditEvent:
        if not actor_id or len(actor_id) > 64:
            raise ValueError("actor_id must be a non-empty synthetic identifier")
        if not synthetic_case_id.startswith("SYN-"):
            raise ValueError("audit events accept synthetic case IDs only")
        if not reason_code or len(reason_code) > 80:
            raise ValueError("reason_code must be a short non-empty code")
        if not is_allowed(actor_role, action):
            raise PermissionError(f"{actor_role.value} cannot perform {action.value}")

        previous_hash = self._events[-1].event_hash if self._events else self.GENESIS
        timestamp = (occurred_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        payload = {
            "sequence": len(self._events) + 1,
            "occurred_at": timestamp.isoformat(),
            "actor_id": actor_id,
            "actor_role": actor_role.value,
            "action": action.value,
            "synthetic_case_id": synthetic_case_id,
            "reason_code": reason_code,
            "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        event = AuditEvent(
            sequence=payload["sequence"],
            occurred_at=payload["occurred_at"],
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            synthetic_case_id=synthetic_case_id,
            reason_code=reason_code,
            previous_hash=previous_hash,
            event_hash=event_hash,
        )
        self._events.append(event)
        return event
