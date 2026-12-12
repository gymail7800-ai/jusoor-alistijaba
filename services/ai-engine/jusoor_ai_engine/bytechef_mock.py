"""Deterministic, side-effect-free ByteChef integration contract prototype.

This module intentionally has no HTTP client, credentials, database, filesystem,
or workflow-runtime dependency. It accepts synthetic case references only.
"""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

NeedCategory = Literal["shelter", "water", "energy", "data", "other"]
Urgency = Literal["low", "normal", "high", "critical"]
SourceChannel = Literal["platform", "telegram", "web"]
Route = Literal["intake_review", "humanitarian_reviewer", "field_planning"]


class ByteChefMockRequest(BaseModel):
    """Synthetic-only request accepted by the mock adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_ref: str = Field(pattern=r"^SYN-[A-Z0-9-]{3,40}$", max_length=44)
    category: NeedCategory
    urgency: Urgency
    source_channel: SourceChannel = "platform"
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9._:-]{8,100}$")
    requested_route: Route = "intake_review"

    @field_validator("case_ref")
    @classmethod
    def normalize_case_ref(cls, value: str) -> str:
        return value.upper()


class ByteChefMockResult(BaseModel):
    """A draft routing result; never represents an executed action."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["awaiting_human_review"] = "awaiting_human_review"
    case_ref: str
    route: Route
    priority: int = Field(ge=1, le=4)
    reason_code: str
    requires_human_approval: Literal[True] = True
    outbound_calls: Literal[False] = False
    database_writes: Literal[False] = False
    beneficiary_decision: Literal["not_made"] = "not_made"


_PRIORITY = {"low": 1, "normal": 2, "high": 3, "critical": 4}
_ROUTE_BY_CATEGORY: dict[NeedCategory, Route] = {
    "shelter": "field_planning",
    "water": "field_planning",
    "energy": "field_planning",
    "data": "intake_review",
    "other": "humanitarian_reviewer",
}


def simulate_workflow(request: ByteChefMockRequest) -> ByteChefMockResult:
    """Return a deterministic routing draft without executing workflow steps."""
    route = request.requested_route
    if route == "intake_review":
        route = _ROUTE_BY_CATEGORY[request.category]

    return ByteChefMockResult(
        case_ref=request.case_ref,
        route=route,
        priority=_PRIORITY[request.urgency],
        reason_code=f"{request.category}:{request.urgency}",
    )
