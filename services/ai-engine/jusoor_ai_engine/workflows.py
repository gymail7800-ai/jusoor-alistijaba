"""Safe, framework-light workflow contracts for Jusoor V3.

These contracts describe queue metadata and legal state transitions only.
They do not persist data, authorize users, or perform external actions.
"""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

WorkStatus = Literal[
    "queued",
    "claimed",
    "in_progress",
    "waiting_human",
    "completed",
    "failed",
    "cancelled",
]
WorkPriority = Literal["low", "normal", "high", "urgent"]
WorkKind = Literal[
    "gap_verification",
    "evidence_review",
    "supplier_offer_review",
    "funding_approval",
    "delivery_review",
    "ai_review",
]
WorkflowEventType = Literal[
    "work_created",
    "work_claimed",
    "work_started",
    "human_review_requested",
    "work_completed",
    "work_failed",
    "work_cancelled",
    "work_requeued",
]

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"claimed", "cancelled"}),
    "claimed": frozenset({"in_progress", "queued", "cancelled"}),
    "in_progress": frozenset({"waiting_human", "completed", "failed", "cancelled"}),
    "waiting_human": frozenset({"queued", "completed", "cancelled"}),
    "failed": frozenset({"queued", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}


def validate_transition(current: WorkStatus, target: WorkStatus) -> None:
    """Raise ValueError when a requested state transition is not permitted."""
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"Invalid work transition: {current} -> {target}")


class WorkItemContract(BaseModel):
    """Minimal queue item; never put beneficiary details or task text here."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    work_id: UUID
    kind: WorkKind
    record_ref: str = Field(min_length=3, max_length=120)
    status: WorkStatus = "queued"
    priority: WorkPriority = "normal"
    owner_ref: str | None = Field(default=None, max_length=120)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    due_at: datetime | None = None
    attempt_count: int = Field(default=0, ge=0, le=20)
    last_safe_error: str | None = Field(default=None, max_length=500)


class WorkflowAuditEventContract(BaseModel):
    """Allowlisted metadata only; no free-form message or beneficiary payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    work_id: UUID
    event_type: WorkflowEventType
    actor_ref: str = Field(min_length=1, max_length=120)
    organization_ref: str = Field(min_length=1, max_length=120)
    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    from_status: WorkStatus | None = None
    to_status: WorkStatus
    correlation_ref: str | None = Field(default=None, max_length=120)
    approval_ref: str | None = Field(default=None, max_length=120)
