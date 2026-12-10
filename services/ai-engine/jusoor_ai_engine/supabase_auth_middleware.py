"""Fail-closed Supabase Auth boundary for internal gateway requests.

A trusted channel adapter must set request.state.verified_channel_context only
after validating the upstream platform signature. An injected resolver must
re-check active membership + channel binding and create/touch the durable session.

Authorization never trusts user_metadata or client-supplied role/organization data.
Only asymmetric Supabase signing algorithms are accepted; legacy HS256 is rejected
until a separately reviewed server-side verification design exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID

import jwt
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from .channel_sessions import (
    AuthorizedChannelSession,
    HmacUpstreamSessionHasher,
    PostgresChannelSessionRepository,
    SessionError,
)
from .identity_lifecycle import HmacActorHasher


Platform = Literal["telegram", "web", "http_bot"]
ALLOWED_MEMBERSHIP_ROLES = frozenset({
    "system_admin", "field_agent", "reviewer", "donor",
    "procurement_officer", "delivery_officer", "independent_auditor",
})


@dataclass(frozen=True, slots=True)
class VerifiedChannelContext:
    """Context emitted only by a trusted, upstream-authenticated channel adapter."""

    platform: Platform
    bot_ref: str
    actor_ref_hash: str
    upstream_session_hash: str

    def __post_init__(self) -> None:
        if not self.bot_ref or len(self.bot_ref) > 120:
            raise ValueError("invalid bot reference")
        for value in (self.actor_ref_hash, self.upstream_session_hash):
            if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                raise ValueError("channel identifiers must be SHA-256 digests")


@dataclass(frozen=True, slots=True)
class ResolvedIdentity:
    """Membership and durable session returned by a server-only resolver."""

    organization_ref: str
    membership_role: str
    session: AuthorizedChannelSession


class TokenVerifier(Protocol):
    def verify(self, token: str) -> dict[str, Any]: ...


class TrustedIdentityResolver(Protocol):
    def resolve(
        self, *, subject_ref: str, channel: VerifiedChannelContext
    ) -> ResolvedIdentity: ...


class IdentityResolutionDenied(Exception):
    """Expected fail-closed denial from membership/binding resolution."""


class SupabaseJwtVerifier:
    """Verify Supabase user JWTs against the project's asymmetric JWKS."""

    def __init__(
        self, *, issuer: str, jwks_url: str, audience: str = "authenticated",
        algorithms: tuple[str, ...] = ("ES256", "RS256"),
    ) -> None:
        if not issuer.startswith("https://") or not jwks_url.startswith("https://"):
            raise ValueError("Supabase issuer and JWKS URL must use HTTPS")
        if not algorithms or any(a not in {"ES256", "RS256"} for a in algorithms):
            raise ValueError("only approved asymmetric JWT algorithms are supported")
        self._issuer = issuer.rstrip("/")
        self._audience = audience
        self._algorithms = list(algorithms)
        self._jwks = jwt.PyJWKClient(
            jwks_url, cache_jwk_set=True, lifespan=600, timeout=5
        )

    def verify(self, token: str) -> dict[str, Any]:
        signing_key = self._jwks.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, signing_key.key, algorithms=self._algorithms,
            audience=self._audience, issuer=self._issuer,
            options={
                "require": ["exp", "iat", "sub", "iss", "aud"],
                "verify_signature": True, "verify_exp": True,
                "verify_iat": True, "verify_aud": True, "verify_iss": True,
            },
        )
        # Anonymous Supabase sessions also use the authenticated Postgres role.
        if claims.get("role") != "authenticated" or claims.get("is_anonymous") is True:
            raise jwt.InvalidTokenError("authenticated user session required")
        try:
            claims["sub"] = str(UUID(str(claims["sub"])))
            claims["session_id"] = str(UUID(str(claims["session_id"])))
        except (KeyError, TypeError, ValueError) as exc:
            raise jwt.InvalidTokenError("invalid subject or session") from exc
        return claims


class TrustedIdentityMiddleware(BaseHTTPMiddleware):
    """Attach a server-resolved channel session to internal gateway requests."""

    def __init__(
        self, app: Any, *, verifier: TokenVerifier, resolver: TrustedIdentityResolver,
        protected_path: str = "/internal/gateway/execute",
    ) -> None:
        super().__init__(app)
        self._verifier = verifier
        self._resolver = resolver
        self._protected_path = protected_path

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.url.path != self._protected_path:
            return await call_next(request)

        authorization = request.headers.get("authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if (
            not separator or scheme.lower() != "bearer" or not token
            or token.strip() != token or len(token) > 8192
        ):
            return JSONResponse(
                status_code=401, content={"detail": "valid_bearer_token_required"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            claims = self._verifier.verify(token)
        except jwt.InvalidTokenError:
            return JSONResponse(
                status_code=401, content={"detail": "invalid_supabase_access_token"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception:
            return JSONResponse(
                status_code=503, content={"detail": "identity_verification_unavailable"}
            )

        channel = getattr(request.state, "verified_channel_context", None)
        if not isinstance(channel, VerifiedChannelContext):
            return JSONResponse(
                status_code=403, content={"detail": "verified_channel_context_required"}
            )

        try:
            resolved = self._resolver.resolve(subject_ref=claims["sub"], channel=channel)
        except IdentityResolutionDenied:
            return JSONResponse(
                status_code=403,
                content={"detail": "active_membership_and_binding_required"},
            )
        except Exception:
            return JSONResponse(
                status_code=503, content={"detail": "identity_resolution_unavailable"}
            )

        if (
            not isinstance(resolved, ResolvedIdentity)
            or not isinstance(resolved.session, AuthorizedChannelSession)
            or resolved.membership_role not in ALLOWED_MEMBERSHIP_ROLES
            or resolved.session.subject_ref != claims["sub"]
            or resolved.session.organization_ref != resolved.organization_ref
            or resolved.session.platform != channel.platform
            or resolved.session.bot_ref != channel.bot_ref
        ):
            return JSONResponse(
                status_code=403, content={"detail": "resolved_identity_context_mismatch"}
            )

        request.state.authorized_channel_session = resolved.session
        request.state.verified_membership_role = resolved.membership_role
        request.state.verified_subject_ref = claims["sub"]
        return await call_next(request)


class PostgresTrustedIdentityResolver:
    """Resolve a web binding + active membership, then authorize a durable session.

    The identity lookup connection must be restricted to the NOLOGIN
    jusoor_channel_session role. The session repository must use a separate
    connection factory that SET ROLEs to that same dedicated role.
    """

    def __init__(
        self,
        *,
        connection_factory,
        session_repository: PostgresChannelSessionRepository,
    ) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory
        self._sessions = session_repository

    def resolve(
        self, *, subject_ref: str, channel: VerifiedChannelContext
    ) -> ResolvedIdentity:
        if not isinstance(channel, VerifiedChannelContext):
            raise IdentityResolutionDenied("verified channel context required")

        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET ROLE jusoor_channel_session")
                cursor.execute(
                    """SELECT b.user_id::text, b.organization_id::text,
                              b.status, m.status, m.role
                       FROM public.channel_bindings AS b
                       JOIN public.organization_memberships AS m
                         ON m.organization_id = b.organization_id
                        AND m.user_id = b.user_id
                       WHERE b.platform = %s
                         AND b.bot_ref = %s
                         AND b.actor_ref_hash = %s""",
                    (
                        channel.platform,
                        channel.bot_ref,
                        channel.actor_ref_hash,
                    ),
                )
                row = cursor.fetchone()

        if row is None:
            raise IdentityResolutionDenied("active membership and binding required")

        bound_subject, organization_ref, binding_status, membership_status, role = row
        if (
            str(bound_subject) != subject_ref
            or binding_status != "active"
            or membership_status != "active"
            or role not in ALLOWED_MEMBERSHIP_ROLES
        ):
            raise IdentityResolutionDenied("active membership and binding required")

        try:
            session = self._sessions.authorize_and_touch(
                platform=channel.platform,
                bot_ref=channel.bot_ref,
                actor_ref_hash=channel.actor_ref_hash,
                upstream_session_hash=channel.upstream_session_hash,
            )
        except SessionError as exc:
            raise IdentityResolutionDenied(
                "durable channel session is not authorized"
            ) from exc

        if (
            session.subject_ref != subject_ref
            or session.organization_ref != str(organization_ref)
            or session.binding_ref == ""
            or session.platform != channel.platform
            or session.bot_ref != channel.bot_ref
        ):
            raise IdentityResolutionDenied("resolved session context mismatch")

        return ResolvedIdentity(
            organization_ref=str(organization_ref),
            membership_role=role,
            session=session,
        )



class SupabaseWebChannelAdapterMiddleware(BaseHTTPMiddleware):
    """Create a web channel context only after Supabase JWT verification.

    Add this middleware after TrustedIdentityMiddleware so Starlette places this
    adapter outside it. Both layers verify the same bearer token independently;
    the identity layer then re-resolves membership, binding, and durable session.
    """

    def __init__(
        self,
        app: Any,
        *,
        verifier: TokenVerifier,
        actor_hasher: HmacActorHasher,
        session_hasher: HmacUpstreamSessionHasher,
        bot_ref: str,
        protected_path: str = "/internal/gateway/execute",
    ) -> None:
        super().__init__(app)
        if not isinstance(bot_ref, str) or not 3 <= len(bot_ref) <= 120:
            raise ValueError("invalid web bot reference")
        self._verifier = verifier
        self._actor_hasher = actor_hasher
        self._session_hasher = session_hasher
        self._bot_ref = bot_ref
        self._protected_path = protected_path

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.url.path != self._protected_path:
            return await call_next(request)

        authorization = request.headers.get("authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if (
            not separator or scheme.lower() != "bearer" or not token
            or token.strip() != token or len(token) > 8192
        ):
            return JSONResponse(
                status_code=401, content={"detail": "valid_bearer_token_required"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            claims = self._verifier.verify(token)
            subject_ref = str(UUID(str(claims["sub"])))
            session_id = str(UUID(str(claims["session_id"])))
            channel = VerifiedChannelContext(
                platform="web",
                bot_ref=self._bot_ref,
                actor_ref_hash=self._actor_hasher.digest(
                    "web", self._bot_ref, subject_ref
                ),
                upstream_session_hash=self._session_hasher.digest(
                    "web", self._bot_ref, session_id
                ),
            )
        except jwt.InvalidTokenError:
            return JSONResponse(
                status_code=401, content={"detail": "invalid_supabase_access_token"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception:
            return JSONResponse(
                status_code=503, content={"detail": "web_identity_adapter_unavailable"}
            )

        request.state.verified_channel_context = channel
        return await call_next(request)
