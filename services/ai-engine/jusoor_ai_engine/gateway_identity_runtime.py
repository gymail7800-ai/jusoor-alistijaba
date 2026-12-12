"""Server-side composition of Supabase JWT, channel binding, and membership checks.

This module has no environment-variable reads, implicit network access, or secret
loading. Production callers must inject a secret manager-backed connection factory,
a private HMAC key, and a hardened JWKS fetcher.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Literal

from .identity_lifecycle import HmacActorHasher
from .channel_sessions import AuthorizedChannelSession
from .gateway_policy import TrustedPrincipal
from .identity_resolver import (
    ChannelContext,
    IdentityResolutionResult,
    resolve_identity,
)
from .postgres_identity_repository import PostgresIdentityRepository
from .supabase_jwt import SupabaseJWTVerifier
from .supabase_jwks_http import SupabaseJWKSHTTPFetcher
from .supabase_jwks_provider import SupabaseJWKSProvider

Platform = Literal["telegram", "web", "http_bot"]


class GatewayIdentityRuntime:
    """Resolve a caller using only server-authenticated channel context."""

    def __init__(
        self,
        *,
        token_verifier: Any,
        memberships: Any,
        bindings: Any,
        actor_hasher: HmacActorHasher,
    ) -> None:
        self._token_verifier = token_verifier
        self._memberships = memberships
        self._bindings = bindings
        self._actor_hasher = actor_hasher

    def resolve_channel_actor(
        self,
        bearer_token: str,
        *,
        platform: Platform,
        bot_ref: str,
        raw_actor_ref: str,
        selected_organization_ref: str | None = None,
    ) -> IdentityResolutionResult:
        """Resolve identity; all channel arguments must come from a trusted adapter.

        Never populate these values from user-controlled message fields, query
        parameters, or a browser-supplied role/organization claim. The raw actor
        reference is hashed before it enters the resolver or database adapter.
        """
        try:
            if (
                not isinstance(raw_actor_ref, str)
                or not raw_actor_ref
                or len(raw_actor_ref) > 256
                or not isinstance(bot_ref, str)
                or not bot_ref
                or len(bot_ref) > 120
                or platform not in {"telegram", "web", "http_bot"}
            ):
                return IdentityResolutionResult(status="invalid_context")
            actor_hash = self._actor_hasher.digest(platform, bot_ref, raw_actor_ref)
            channel = ChannelContext(
                platform=platform,
                bot_ref=bot_ref,
                actor_ref_hash=actor_hash,
            )
        except Exception:
            return IdentityResolutionResult(status="invalid_context")

        return resolve_identity(
            bearer_token,
            channel,
            token_verifier=self._token_verifier,
            memberships=self._memberships,
            bindings=self._bindings,
            selected_organization_ref=selected_organization_ref,
        )


def build_postgres_gateway_identity_runtime(
    *,
    issuer: str,
    fetch_jwks: Callable[[str], Mapping[str, Any]] | None = None,
    connection_factory: Callable[[], Any],
    actor_hash_secret: bytes,
    audience: str = "authenticated",
    jwks_cache_ttl_seconds: int = 600,
) -> GatewayIdentityRuntime:
    """Compose the production adapters without loading or exposing credentials.

    connection_factory must connect as the dedicated read-only identity role,
    not postgres, service_role, or the lifecycle writer. actor_hash_secret must
    be obtained from a server-side secret manager. fetch_jwks must use HTTPS,
    certificate validation, a short timeout, and disabled redirects.
    """
    jwks_fetcher = fetch_jwks or SupabaseJWKSHTTPFetcher(issuer)
    provider = SupabaseJWKSProvider(
        issuer=issuer,
        fetch_json=jwks_fetcher,
        ttl_seconds=jwks_cache_ttl_seconds,
    )
    verifier = SupabaseJWTVerifier(
        jwks_provider=provider,
        issuer=issuer,
        audience=audience,
    )
    repository = PostgresIdentityRepository(connection_factory)
    hasher = HmacActorHasher(actor_hash_secret)
    return GatewayIdentityRuntime(
        token_verifier=verifier,
        memberships=repository,
        bindings=repository,
        actor_hasher=hasher,
    )



class PostgresSessionPrincipalResolver:
    """Resolve the active role for the organization bound to a trusted session.

    A user may legitimately belong to multiple organizations. The authorized
    channel session already identifies the organization selected by the verified
    binding, so this adapter requires exactly one active membership in THAT
    organization rather than globally requiring a single membership.
    """

    def __init__(self, memberships: Any) -> None:
        if not callable(getattr(memberships, "list_for_subject", None)):
            raise TypeError("a trusted membership repository is required")
        self._memberships = memberships

    def resolve_for_session(
        self, session: AuthorizedChannelSession
    ) -> TrustedPrincipal:
        if not isinstance(session, AuthorizedChannelSession):
            raise ValueError("trusted authorized channel session required")
        records = self._memberships.list_for_subject(session.subject_ref)
        scoped = [
            item for item in records
            if item.subject_ref == session.subject_ref
            and item.organization_ref == session.organization_ref
        ]
        if len(scoped) != 1 or scoped[0].active is not True:
            raise ValueError("active organization membership required")
        membership = scoped[0]
        return TrustedPrincipal(
            subject_ref=session.subject_ref,
            organization_ref=session.organization_ref,
            role=membership.role,
            authentication_method="supabase_jwt",
            membership_active=True,
            channel_binding_verified=True,
        )
