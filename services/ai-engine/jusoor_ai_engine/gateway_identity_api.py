"""Internal FastAPI identity-resolution ingress for the Jusoor Gateway.

This router is intentionally not mounted by a global app and does not create
credentials, database connections, or trusted channel context. A separately
reviewed server-side adapter/middleware must authenticate the inbound channel
and set request.state.trusted_channel_context before this route can resolve it.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .gateway_identity_runtime import GatewayIdentityRuntime

Platform = Literal["telegram", "web", "http_bot"]


class TrustedChannelContext(BaseModel):
    """Context placed on request.state only by authenticated server middleware."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    platform: Platform
    bot_ref: str = Field(min_length=3, max_length=120)
    actor_ref: str = Field(min_length=1, max_length=256)
    selected_organization_ref: str | None = Field(default=None, min_length=3, max_length=120)


class IdentityResponse(BaseModel):
    """Minimal resolved identity; never includes bearer tokens or channel identifiers."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject_ref: str
    organization_ref: str
    role: str
    authentication_method: Literal["supabase_jwt"] = "supabase_jwt"
    membership_active: Literal[True] = True
    channel_binding_verified: Literal[True] = True


def create_identity_router(runtime: GatewayIdentityRuntime) -> APIRouter:
    """Create an unmounted router; the host app controls trusted middleware wiring."""
    router = APIRouter(prefix="/internal/identity", tags=["internal-identity"])

    @router.post("/resolve", response_model=IdentityResponse)
    async def resolve_request(request: Request) -> IdentityResponse:
        # No JSON/body/query/header fields are accepted for channel or tenant identity.
        trusted = getattr(request.state, "trusted_channel_context", None)
        if not isinstance(trusted, TrustedChannelContext):
            raise HTTPException(status_code=403, detail="trusted_channel_context_required")

        authorization = request.headers.get("authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token or token.strip() != token:
            raise HTTPException(status_code=401, detail="invalid_bearer_token")

        result = runtime.resolve_channel_actor(
            token,
            platform=trusted.platform,
            bot_ref=trusted.bot_ref,
            raw_actor_ref=trusted.actor_ref,
            selected_organization_ref=trusted.selected_organization_ref,
        )
        if result.status == "invalid_token":
            raise HTTPException(status_code=401, detail="invalid_bearer_token")
        if result.status == "invalid_context":
            raise HTTPException(status_code=403, detail="invalid_trusted_channel_context")
        if result.status != "resolved" or result.identity is None:
            # Do not reveal whether a binding, membership, or tenant exists.
            raise HTTPException(status_code=403, detail="identity_not_authorized")

        identity = result.identity
        return IdentityResponse(
            subject_ref=identity.subject_ref,
            organization_ref=identity.organization_ref,
            role=identity.role,
        )

    return router
