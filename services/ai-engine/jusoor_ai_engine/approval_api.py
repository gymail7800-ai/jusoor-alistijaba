"""Authenticated, unmounted HTTP API for human approval requests.

The host must inject a cryptographic Supabase JWT verifier, a server-side
membership repository, a persistent HumanApprovalService, and its secret-backed
digest implementation. No client-supplied role or requester identity is trusted.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .approval_workflow import ApprovalActor, ApprovalError, HumanApprovalService
from .authorization_policy import Action


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class CreateApprovalRequest(StrictRequest):
    organization_ref: str = Field(min_length=3, max_length=120)
    action: Action
    record_ref: str | None = Field(default=None, min_length=1, max_length=120)
    message_text: str = Field(min_length=1, max_length=1000)


class ApprovalDecisionRequest(StrictRequest):
    organization_ref: str = Field(min_length=3, max_length=120)


class ApprovalAPIResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    approval_ref: str
    status: Literal["pending", "approved", "rejected"]
    expires_at: datetime


def _bearer_token(authorization: str | None) -> str:
    scheme, separator, token = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not token
        or token.strip() != token
        or " " in token
    ):
        raise HTTPException(status_code=401, detail="invalid_bearer_token")
    return token


def _verified_subject(token: str, token_verifier) -> str:
    try:
        claims = token_verifier.verify(token)
    except Exception:
        claims = None
    subject_ref = getattr(claims, "subject_ref", None)
    if not isinstance(subject_ref, str) or not subject_ref or len(subject_ref) > 120:
        raise HTTPException(status_code=401, detail="invalid_bearer_token")
    return subject_ref


def _active_actor(*, subject_ref: str, organization_ref: str, memberships) -> ApprovalActor:
    try:
        records = memberships.list_for_subject(subject_ref)
    except Exception:
        raise HTTPException(status_code=503, detail="identity_service_unavailable")

    selected = [
        item for item in records
        if getattr(item, "subject_ref", None) == subject_ref
        and getattr(item, "organization_ref", None) == organization_ref
    ]
    if len(selected) != 1 or getattr(selected[0], "active", None) is not True:
        # Do not disclose whether another organization or membership exists.
        raise HTTPException(status_code=404, detail="approval_resource_not_found")
    try:
        return ApprovalActor(
            subject_ref=subject_ref,
            organization_ref=organization_ref,
            role=selected[0].role,
            membership_active=True,
        )
    except (AttributeError, ValidationError):
        raise HTTPException(status_code=403, detail="active_membership_required")


def create_approval_router(
    *,
    token_verifier,
    memberships,
    approval_service: HumanApprovalService,
) -> APIRouter:
    """Build an unmounted router; all dependencies must be trusted server adapters."""
    router = APIRouter(prefix="/internal/approvals", tags=["internal-human-approvals"])

    @router.post("", response_model=ApprovalAPIResponse, status_code=201)
    def create_request(
        payload: CreateApprovalRequest,
        authorization: str | None = Header(default=None),
    ) -> ApprovalAPIResponse:
        subject_ref = _verified_subject(_bearer_token(authorization), token_verifier)
        actor = _active_actor(
            subject_ref=subject_ref,
            organization_ref=payload.organization_ref,
            memberships=memberships,
        )
        try:
            item = approval_service.request(
                actor,
                payload.action,
                payload.record_ref,
                payload.message_text,
            )
        except ApprovalError:
            raise HTTPException(status_code=403, detail="approval_request_not_permitted")
        except Exception:
            raise HTTPException(status_code=503, detail="approval_service_unavailable")
        if item.status != "pending":
            raise HTTPException(status_code=503, detail="approval_service_unavailable")
        return ApprovalAPIResponse(
            approval_ref=item.approval_ref,
            status="pending",
            expires_at=item.expires_at,
        )

    def decide(
        approval_ref: str,
        payload: ApprovalDecisionRequest,
        authorization: str | None,
        *,
        decision: Literal["approve", "reject"],
    ) -> ApprovalAPIResponse:
        subject_ref = _verified_subject(_bearer_token(authorization), token_verifier)
        actor = _active_actor(
            subject_ref=subject_ref,
            organization_ref=payload.organization_ref,
            memberships=memberships,
        )
        try:
            if decision == "approve":
                item = approval_service.approve(approval_ref, actor)
                expected_status = "approved"
            else:
                item = approval_service.reject(approval_ref, actor)
                expected_status = "rejected"
        except ApprovalError:
            # Same response for missing, expired, cross-org, self, or ineligible.
            raise HTTPException(status_code=404, detail="approval_resource_not_found")
        except Exception:
            raise HTTPException(status_code=503, detail="approval_service_unavailable")
        if item.status != expected_status:
            raise HTTPException(status_code=404, detail="approval_resource_not_found")
        return ApprovalAPIResponse(
            approval_ref=item.approval_ref,
            status=expected_status,
            expires_at=item.expires_at,
        )

    @router.post("/{approval_ref}/approve", response_model=ApprovalAPIResponse)
    def approve_request(
        approval_ref: str = Path(min_length=3, max_length=120),
        payload: ApprovalDecisionRequest = ...,
        authorization: str | None = Header(default=None),
    ) -> ApprovalAPIResponse:
        return decide(approval_ref, payload, authorization, decision="approve")

    @router.post("/{approval_ref}/reject", response_model=ApprovalAPIResponse)
    def reject_request(
        approval_ref: str = Path(min_length=3, max_length=120),
        payload: ApprovalDecisionRequest = ...,
        authorization: str | None = Header(default=None),
    ) -> ApprovalAPIResponse:
        return decide(approval_ref, payload, authorization, decision="reject")

    return router
