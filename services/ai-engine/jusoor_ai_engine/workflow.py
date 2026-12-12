"""Deterministic, auditable intake policy primitives.

This module is intentionally independent of LLMs, databases, and external side effects.
It can be called by an authenticated server-side workflow once persistence is wired in.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class CaseStatus(str, Enum):
    RECEIVED = "received"
    NEEDS_INFORMATION = "needs_information"
    DUPLICATE_REVIEW = "duplicate_review"
    CLASSIFIED = "classified"
    PRIORITIZED = "prioritized"
    PROPOSAL_READY = "proposal_ready"
    APPROVAL_REQUIRED = "approval_required"
    EXECUTING = "executing"
    COMPLETED = "completed"
    BLOCKED = "blocked"


ALLOWED_TRANSITIONS: dict[CaseStatus, set[CaseStatus]] = {
    CaseStatus.RECEIVED: {CaseStatus.NEEDS_INFORMATION, CaseStatus.DUPLICATE_REVIEW, CaseStatus.CLASSIFIED, CaseStatus.BLOCKED},
    CaseStatus.NEEDS_INFORMATION: {CaseStatus.RECEIVED, CaseStatus.BLOCKED},
    CaseStatus.DUPLICATE_REVIEW: {CaseStatus.CLASSIFIED, CaseStatus.BLOCKED},
    CaseStatus.CLASSIFIED: {CaseStatus.PRIORITIZED, CaseStatus.BLOCKED},
    CaseStatus.PRIORITIZED: {CaseStatus.PROPOSAL_READY, CaseStatus.APPROVAL_REQUIRED, CaseStatus.BLOCKED},
    CaseStatus.PROPOSAL_READY: {CaseStatus.APPROVAL_REQUIRED, CaseStatus.BLOCKED},
    CaseStatus.APPROVAL_REQUIRED: {CaseStatus.EXECUTING, CaseStatus.BLOCKED},
    CaseStatus.EXECUTING: {CaseStatus.COMPLETED, CaseStatus.BLOCKED},
    CaseStatus.COMPLETED: set(),
    CaseStatus.BLOCKED: {CaseStatus.RECEIVED},
}


class DuplicateCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=3, max_length=120)
    similarity: float = Field(ge=0, le=1)
    evidence_codes: list[str] = Field(default_factory=list, max_length=12)


class IntakeAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_reference: str = Field(min_length=3, max_length=120)
    missing_fields: list[str] = Field(default_factory=list, max_length=40)
    duplicate_candidates: list[DuplicateCandidate] = Field(default_factory=list, max_length=20)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    classification_confidence: float | None = Field(default=None, ge=0, le=1)
    proposed_priority: Literal["critical", "high", "medium", "low"] | None = None


class DecisionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision_id: str
    case_reference: str
    policy_version: str
    decision: Literal["request_information", "human_duplicate_review", "classify", "classification_review"]
    status: CaseStatus
    reason_codes: list[str]
    evidence: dict[str, object]
    requires_human_approval: bool
    created_at: datetime


def assess_intake(assessment: IntakeAssessment) -> DecisionRecord:
    """Apply conservative intake rules; never reject or award aid automatically."""
    reasons: list[str] = []
    evidence: dict[str, object] = {
        "missing_fields": sorted(set(assessment.missing_fields)),
        "candidate_count": len(assessment.duplicate_candidates),
    }

    if assessment.missing_fields:
        reasons.append("required_information_missing")
        decision = "request_information"
        status = CaseStatus.NEEDS_INFORMATION
        requires_approval = False
    else:
        strongest = max(
            assessment.duplicate_candidates,
            key=lambda candidate: candidate.similarity,
            default=None,
        )
        if strongest and strongest.similarity >= 0.96:
            reasons.extend(["high_similarity_candidate", "manual_confirmation_required"])
            evidence["strongest_candidate"] = {
                "reference": strongest.reference,
                "similarity": strongest.similarity,
                "evidence_codes": strongest.evidence_codes,
            }
            decision = "human_duplicate_review"
            status = CaseStatus.DUPLICATE_REVIEW
            requires_approval = True
        elif not assessment.category or assessment.classification_confidence is None:
            reasons.append("classification_not_available")
            decision = "classification_review"
            status = CaseStatus.RECEIVED
            requires_approval = True
        elif assessment.classification_confidence < 0.80:
            reasons.append("classification_confidence_below_threshold")
            decision = "classification_review"
            status = CaseStatus.RECEIVED
            requires_approval = True
        else:
            reasons.append("intake_complete_classification_available")
            decision = "classify"
            status = CaseStatus.CLASSIFIED
            requires_approval = False
            evidence["classification"] = {
                "category": assessment.category,
                "confidence": assessment.classification_confidence,
            }

    return DecisionRecord(
        decision_id=str(uuid4()),
        case_reference=assessment.case_reference,
        policy_version="intake-v1",
        decision=decision,
        status=status,
        reason_codes=reasons,
        evidence=evidence,
        requires_human_approval=requires_approval,
        created_at=datetime.now(timezone.utc),
    )


def validate_transition(current: CaseStatus, target: CaseStatus) -> None:
    """Raise ValueError for any lifecycle transition not explicitly allowed."""
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"transition_not_allowed:{current.value}->{target.value}")
