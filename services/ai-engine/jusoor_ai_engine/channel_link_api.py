"""Authenticated account-side API for issuing a one-time channel-link challenge.

The router is intentionally unmounted. Host integration must provide a real
Supabase JWT verifier, a server-side membership repository, an allowlist of
bot references, and a secret-manager-backed ChannelLinkService.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .channel_linking import ChannelLinkService, VerifiedLinkAccount

Platform = Literal["telegram", "http_bot"]


class IssueChannelLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    platform: Platform
    bot_ref: str = Field(min_length=3, max_length=120)
    organization_ref: str = Field(min_length=3, max_length=120)


class IssueChannelLinkResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    challenge: str
    expires_in_seconds: Literal[300] = 300
    delivery_instruction: Literal["Send this code to the selected bot in a private chat"] = (
        "Send this code to the selected bot in a private chat"
    )


def create_channel_link_router(
    *,
    token_verifier,
    memberships,
    link_service: ChannelLinkService,
    allowed_bots: frozenset[tuple[str, str]],
) -> APIRouter:
    """Build an unmounted API router; dependencies must be trusted server adapters."""
    if not isinstance(allowed_bots, frozenset) or not allowed_bots:
        raise ValueError("an explicit non-empty bot allowlist is required")

    router = APIRouter(prefix="/internal/channel-links", tags=["internal-channel-linking"])

    @router.post("", response_model=IssueChannelLinkResponse)
    def issue_challenge(
        payload: IssueChannelLinkRequest,
        authorization: str | None = Header(default=None),
    ) -> IssueChannelLinkResponse:
        if (payload.platform, payload.bot_ref) not in allowed_bots:
            raise HTTPException(status_code=404, detail="channel_target_unavailable")

        scheme, separator, token = (authorization or "").partition(" ")
        if not separator or scheme.lower() != "bearer" or not token or token.strip() != token:
            raise HTTPException(status_code=401, detail="invalid_bearer_token")

        try:
            claims = token_verifier.verify(token)
        except Exception:
            claims = None
        if claims is None:
            raise HTTPException(status_code=401, detail="invalid_bearer_token")

        try:
            records = memberships.list_for_subject(claims.subject_ref)
        except Exception:
            raise HTTPException(status_code=503, detail="identity_service_unavailable")

        selected = [
            item for item in records
            if item.subject_ref == claims.subject_ref
            and item.organization_ref == payload.organization_ref
        ]
        if len(selected) != 1 or selected[0].active is not True:
            raise HTTPException(status_code=403, detail="active_membership_required")

        membership = selected[0]
        account = VerifiedLinkAccount(
            subject_ref=claims.subject_ref,
            organization_ref=membership.organization_ref,
            role=membership.role,
            membership_active=True,
        )
        try:
            challenge = link_service.issue(
                account, platform=payload.platform, bot_ref=payload.bot_ref
            )
        except Exception:
            # Do not leak database errors or challenge material.
            raise HTTPException(status_code=503, detail="channel_link_unavailable")
        return IssueChannelLinkResponse(challenge=challenge)

    return router
