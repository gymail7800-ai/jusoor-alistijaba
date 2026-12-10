"""Authenticated channel-binding inventory and revocation API.

The router is intentionally unmounted. It requires verified Supabase JWT claims,
current server-side membership records, a read-only binding inventory adapter,
and a separate transactional lifecycle writer. Actor hashes and raw channel IDs
are never included in API responses.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from .authorization_policy import can_perform
from .identity_lifecycle import LifecycleAuditEvent, LifecycleError

ReasonCode = Literal["user_request", "administrative_cleanup"]


class ChannelBindingItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_ref: str
    platform: str
    bot_ref: str
    status: str
    activated_at: datetime | None = None
    is_mine: bool


class ChannelBindingListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    organization_ref: str
    items: list[ChannelBindingItem]


class ChannelBindingRevokeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    binding_ref: str
    status: Literal["revoked"]


def _bearer_subject(authorization: str | None, token_verifier):
    scheme, separator, token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token or token.strip() != token:
        raise HTTPException(status_code=401, detail="invalid_bearer_token")
    try:
        claims = token_verifier.verify(token)
    except Exception:
        claims = None
    if claims is None or not isinstance(getattr(claims, "subject_ref", None), str):
        raise HTTPException(status_code=401, detail="invalid_bearer_token")
    return claims.subject_ref


def _active_membership(memberships, subject_ref: str, organization_ref: str):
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
        raise HTTPException(status_code=403, detail="active_membership_required")
    return selected[0]


def create_channel_binding_router(
    *,
    token_verifier,
    memberships,
    binding_reader,
    lifecycle_writer,
) -> APIRouter:
    """Create an unmounted account-side router; all adapters are server-only."""
    router = APIRouter(
        prefix="/internal/channel-bindings",
        tags=["internal-channel-bindings"],
    )

    @router.get("", response_model=ChannelBindingListResponse)
    def list_bindings(
        organization_ref: str = Query(min_length=3, max_length=120),
        authorization: str | None = Header(default=None),
    ) -> ChannelBindingListResponse:
        subject_ref = _bearer_subject(authorization, token_verifier)
        membership = _active_membership(memberships, subject_ref, organization_ref)
        try:
            # The read adapter rechecks active membership and admin role inside
            # the inventory query to avoid stale authorization between calls.
            records = binding_reader.list_bindings_for_organization(
                organization_ref, subject_ref
            )
        except Exception:
            raise HTTPException(status_code=503, detail="binding_inventory_unavailable")
        return ChannelBindingListResponse(
            organization_ref=organization_ref,
            items=[
                ChannelBindingItem(
                    binding_ref=item.binding_ref,
                    platform=item.platform,
                    bot_ref=item.bot_ref,
                    status=item.status,
                    activated_at=item.activated_at,
                    is_mine=(item.subject_ref == subject_ref),
                )
                for item in records
            ],
        )

    @router.delete("/{binding_ref}", response_model=ChannelBindingRevokeResponse)
    def revoke_binding(
        binding_ref: str,
        authorization: str | None = Header(default=None),
    ) -> ChannelBindingRevokeResponse:
        subject_ref = _bearer_subject(authorization, token_verifier)
        try:
            binding = lifecycle_writer.get_binding(binding_ref)
        except LifecycleError:
            binding = None
        except Exception:
            raise HTTPException(status_code=503, detail="binding_service_unavailable")
        if binding is None:
            raise HTTPException(status_code=404, detail="channel_binding_not_found")

        membership = _active_membership(
            memberships, subject_ref, binding.organization_ref
        )
        is_owner = binding.subject_ref == subject_ref
        is_admin = can_perform(membership.role, "manage_members")
        if not is_owner and not is_admin:
            raise HTTPException(status_code=404, detail="channel_binding_not_found")
        if binding.status == "revoked":
            raise HTTPException(status_code=409, detail="channel_binding_already_revoked")

        event = LifecycleAuditEvent(
            event_ref=f"evt-{uuid4().hex}",
            action="channel_binding_revoked",
            organization_ref=binding.organization_ref,
            actor_ref=subject_ref,
            target_ref=binding.subject_ref,
            resource_ref=binding.binding_ref,
            occurred_at=datetime.now(timezone.utc),
            reason_code="user_request" if is_owner else "administrative_cleanup",
        )
        try:
            result = lifecycle_writer.revoke_binding(binding.binding_ref, event)
        except LifecycleError:
            raise HTTPException(status_code=409, detail="channel_binding_transition_conflict")
        except Exception:
            raise HTTPException(status_code=503, detail="binding_service_unavailable")
        return ChannelBindingRevokeResponse(
            binding_ref=result.binding_ref, status="revoked"
        )

    return router
