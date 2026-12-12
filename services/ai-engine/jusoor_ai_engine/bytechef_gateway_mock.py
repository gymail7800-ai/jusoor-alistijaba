"""Fail-closed, local-only authorization envelope for the ByteChef mock.

This module does not authenticate callers or verify approvals. A future host must
supply a context produced by trusted server middleware and a durable approval
service. It never contacts ByteChef or performs external side effects.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .bytechef_mock import ByteChefMockRequest


class TrustedWorkflowContext(BaseModel):
    """Claims that must originate from a trusted server-side authorization layer."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    actor_ref: str = Field(min_length=3, max_length=128)
    organization_ref: str = Field(min_length=3, max_length=128)
    role: Literal["reviewer"]
    request_id: str = Field(pattern=r"^[A-Za-z0-9._:-]{8,100}$")
    expires_at: datetime
    identity_verified: Literal[True]
    membership_active: Literal[True]
    approval_verified: Literal[True]
    approval_ref: str = Field(min_length=3, max_length=128)


class MockDispatchEnvelope(BaseModel):
    """A prepared local envelope; it is explicitly not a dispatch or execution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["mock_prepared_not_sent"] = "mock_prepared_not_sent"
    actor_ref: str
    organization_ref: str
    request_id: str
    approval_ref: str
    case_ref: str
    category: str
    urgency: str
    external_dispatch: Literal[False] = False
    database_writes: Literal[False] = False
    requires_human_review: Literal[True] = True


def prepare_mock_dispatch(
    request: ByteChefMockRequest,
    context: TrustedWorkflowContext,
    *,
    now: datetime | None = None,
) -> MockDispatchEnvelope:
    """Prepare a synthetic envelope only after all supplied gates pass.

    The caller is responsible for proving that context came from trusted
    middleware and a durable approval ledger. This function cannot establish
    those facts and deliberately has no network or database dependencies.
    """
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("timezone_aware_time_required")
    if context.expires_at.tzinfo is None or context.expires_at.utcoffset() is None:
        raise ValueError("timezone_aware_expiry_required")
    if current >= context.expires_at:
        raise PermissionError("workflow_context_expired")

    return MockDispatchEnvelope(
        actor_ref=context.actor_ref,
        organization_ref=context.organization_ref,
        request_id=context.request_id,
        approval_ref=context.approval_ref,
        case_ref=request.case_ref,
        category=request.category,
        urgency=request.urgency,
    )
