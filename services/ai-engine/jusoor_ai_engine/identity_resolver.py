"""Fail-closed identity resolution contracts for the future Jusoor Gateway.

No JWT implementation, database access, network access, persistence, or logging is
provided here. Production adapters must be injected and independently reviewed.
"""
from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .authorization_policy import Role

Ref = str


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class TokenClaims(StrictModel):
    """Claims returned only by a trusted TokenVerifier after cryptographic checks."""
    subject_ref: Ref = Field(min_length=3, max_length=120)
    issuer: str = Field(min_length=1, max_length=200)
    audience: str = Field(min_length=1, max_length=200)
    expires_at: int = Field(ge=1)


class MembershipRecord(StrictModel):
    subject_ref: Ref = Field(min_length=3, max_length=120)
    organization_ref: Ref = Field(min_length=3, max_length=120)
    role: Role
    active: bool


class ChannelBinding(StrictModel):
    platform: Literal["telegram", "web", "http_bot"]
    bot_ref: Ref = Field(min_length=3, max_length=120)
    actor_ref_hash: str = Field(min_length=32, max_length=128)
    subject_ref: Ref = Field(min_length=3, max_length=120)
    active: bool


class ChannelContext(StrictModel):
    """Identifiers resolved from the authenticated adapter, not user message fields."""
    platform: Literal["telegram", "web", "http_bot"]
    bot_ref: Ref = Field(min_length=3, max_length=120)
    actor_ref_hash: str = Field(min_length=32, max_length=128)


class VerifiedIdentity(StrictModel):
    subject_ref: Ref = Field(min_length=3, max_length=120)
    organization_ref: Ref = Field(min_length=3, max_length=120)
    role: Role
    authentication_method: Literal["supabase_jwt"] = "supabase_jwt"
    membership_active: Literal[True] = True
    channel_binding_verified: Literal[True] = True


class IdentityResolutionResult(StrictModel):
    status: Literal[
        "resolved",
        "invalid_token",
        "no_membership",
        "ambiguous_membership",
        "inactive_membership",
        "channel_not_bound",
        "binding_mismatch",
        "invalid_context",
    ]
    identity: VerifiedIdentity | None = None


class TokenVerifier(Protocol):
    def verify(self, bearer_token: str) -> TokenClaims | None: ...


class MembershipRepository(Protocol):
    def list_for_subject(self, subject_ref: str) -> list[MembershipRecord]: ...


class ChannelBindingRepository(Protocol):
    def find_binding(
        self, platform: str, bot_ref: str, actor_ref_hash: str
    ) -> ChannelBinding | None: ...


def resolve_identity(
    bearer_token: str,
    channel: ChannelContext,
    *,
    token_verifier: TokenVerifier,
    memberships: MembershipRepository,
    bindings: ChannelBindingRepository,
    selected_organization_ref: str | None = None,
) -> IdentityResolutionResult:
    """Resolve identity from verified token + server-side membership + channel binding.

    selected_organization_ref must come from trusted server/UI context. Never pass
    an organization, role, subject, or binding claim from an inbound chat payload.
    """
    if not isinstance(bearer_token, str) or not bearer_token.strip():
        return IdentityResolutionResult(status="invalid_token")

    try:
        verified = token_verifier.verify(bearer_token)
    except Exception:
        # Fail closed; deliberately do not expose exception or token contents.
        return IdentityResolutionResult(status="invalid_token")
    if not isinstance(verified, TokenClaims):
        return IdentityResolutionResult(status="invalid_token")

    try:
        binding = bindings.find_binding(
            channel.platform, channel.bot_ref, channel.actor_ref_hash
        )
    except Exception:
        return IdentityResolutionResult(status="channel_not_bound")
    if binding is None or not binding.active:
        return IdentityResolutionResult(status="channel_not_bound")
    if (
        binding.platform != channel.platform
        or binding.bot_ref != channel.bot_ref
        or binding.actor_ref_hash != channel.actor_ref_hash
        or binding.subject_ref != verified.subject_ref
    ):
        return IdentityResolutionResult(status="binding_mismatch")

    try:
        found = memberships.list_for_subject(verified.subject_ref)
    except Exception:
        return IdentityResolutionResult(status="no_membership")
    if not found or any(item.subject_ref != verified.subject_ref for item in found):
        return IdentityResolutionResult(status="no_membership")

    if selected_organization_ref is not None:
        found = [
            item for item in found
            if item.organization_ref == selected_organization_ref
        ]
        if not found:
            return IdentityResolutionResult(status="no_membership")
    elif len(found) > 1:
        return IdentityResolutionResult(status="ambiguous_membership")

    if len(found) != 1:
        return IdentityResolutionResult(status="ambiguous_membership")

    membership = found[0]
    if not membership.active:
        return IdentityResolutionResult(status="inactive_membership")

    return IdentityResolutionResult(
        status="resolved",
        identity=VerifiedIdentity(
            subject_ref=verified.subject_ref,
            organization_ref=membership.organization_ref,
            role=membership.role,
        ),
    )
