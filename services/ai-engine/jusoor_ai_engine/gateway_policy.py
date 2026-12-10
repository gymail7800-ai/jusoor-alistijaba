"""Pure deny-by-default decision contract for the future Jusoor Gateway.

This module does not authenticate tokens, resolve memberships, query records, or
perform writes. Its inputs MUST be constructed by a trusted server-side identity
and membership resolver, never from channel/client payload fields.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .authorization_policy import Action, Role, can_perform

AuthenticationMethod = Literal["supabase_jwt"]
DataClassification = Literal["synthetic", "deidentified", "personal", "sensitive"]

# These capabilities are consequential and must never be executed merely because
# a policy check returned allow. A separate human approval workflow is required.
HUMAN_APPROVAL_ACTIONS = frozenset({
    "submit_for_verification",
    "verify_gap",
    "approve_publication",
    "submit_funding_pledge",
    "submit_supplier_offer",
    "compare_supplier_offers",
    "record_delivery_evidence",
    "submit_delivery_for_review",
    "manage_members",
    "manage_system_settings",
})

AI_ALLOWED_CLASSIFICATIONS = frozenset({"synthetic", "deidentified"})

RECORD_SCOPED_ACTIONS = frozenset({
    "view_assigned_record",
    "update_own_draft",
    "upload_evidence",
    "submit_for_verification",
    "verify_gap",
    "approve_publication",
    "submit_funding_pledge",
    "submit_supplier_offer",
    "compare_supplier_offers",
    "record_delivery_evidence",
    "submit_delivery_for_review",
})


class TrustedPrincipal(BaseModel):
    """Internal identity assertion created only after server-side verification."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    subject_ref: str = Field(min_length=3, max_length=120)
    organization_ref: str = Field(min_length=3, max_length=120)
    role: Role
    authentication_method: AuthenticationMethod
    membership_active: bool
    channel_binding_verified: bool


class GatewayAuthorizationRequest(BaseModel):
    """Narrow request intent; no user-supplied role or identity fields."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    organization_ref: str = Field(min_length=3, max_length=120)
    action: Action
    data_classification: DataClassification
    record_ref: str | None = Field(default=None, min_length=3, max_length=120)


class GatewayDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    allowed: bool
    reason: Literal[
        "allowed",
        "inactive_membership",
        "organization_mismatch",
        "channel_not_bound",
        "capability_denied",
        "ai_data_scope_denied",
        "record_scope_required",
        "record_access_not_verified",
        "human_approval_required",
    ]
    requires_human_approval: bool
    writes_performed: Literal[False] = False
    external_delivery_performed: Literal[False] = False


def authorize_gateway_request(
    principal: TrustedPrincipal,
    request: GatewayAuthorizationRequest,
    *,
    record_access_verified: bool = False,
    human_approval_verified: bool = False,
) -> GatewayDecision:
    """Evaluate an already-authenticated principal; never executes the action."""
    if principal.membership_active is not True:
        return GatewayDecision(
            allowed=False, reason="inactive_membership",
            requires_human_approval=False,
        )
    if principal.channel_binding_verified is not True:
        return GatewayDecision(
            allowed=False, reason="channel_not_bound",
            requires_human_approval=False,
        )
    if principal.organization_ref != request.organization_ref:
        return GatewayDecision(
            allowed=False, reason="organization_mismatch",
            requires_human_approval=False,
        )
    if not can_perform(principal.role, request.action):
        return GatewayDecision(
            allowed=False, reason="capability_denied",
            requires_human_approval=False,
        )
    if principal.role == "ai_agent" and (
        request.data_classification not in AI_ALLOWED_CLASSIFICATIONS
        or request.action != "submit_advisory_draft"
        and request.action != "read_synthetic_or_deidentified_input"
    ):
        return GatewayDecision(
            allowed=False, reason="ai_data_scope_denied",
            requires_human_approval=False,
        )
    if request.action in RECORD_SCOPED_ACTIONS:
        if request.record_ref is None:
            return GatewayDecision(
                allowed=False, reason="record_scope_required",
                requires_human_approval=False,
            )
        if record_access_verified is not True:
            return GatewayDecision(
                allowed=False, reason="record_access_not_verified",
                requires_human_approval=False,
            )

    if request.action in HUMAN_APPROVAL_ACTIONS and human_approval_verified is not True:
        return GatewayDecision(
            allowed=False, reason="human_approval_required",
            requires_human_approval=True,
        )

    return GatewayDecision(
        allowed=True,
        reason="allowed",
        requires_human_approval=request.action in HUMAN_APPROVAL_ACTIONS,
    )
