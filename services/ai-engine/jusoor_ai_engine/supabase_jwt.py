"""Cryptographic Supabase JWT verification using an injected JWKS source.

This module performs local signature/claim verification only. It deliberately has
no HTTP client, environment access, key cache, or implicit network/JWKS retrieval.
"""
from __future__ import annotations

from typing import Mapping, Protocol

import jwt
from jwt import InvalidTokenError

from .identity_resolver import TokenClaims


ALLOWED_ALGORITHMS = frozenset({"RS256", "ES256"})
MAX_TOKEN_LENGTH = 16_384


class JwksProvider(Protocol):
    def get_signing_key(self, key_id: str) -> Mapping[str, object] | None: ...


class SupabaseJWTVerifier:
    """Verify Supabase asymmetric JWTs against a trusted, injected JWKS provider.

    Configure issuer as the exact project Auth issuer, normally
    https://<project-ref>.supabase.co/auth/v1, and audience as "authenticated".
    JWKS retrieval/refresh must be implemented by a separately reviewed provider.
    """

    def __init__(
        self,
        *,
        jwks_provider: JwksProvider,
        issuer: str,
        audience: str = "authenticated",
        leeway_seconds: int = 0,
    ) -> None:
        if not issuer or not audience:
            raise ValueError("issuer and audience are required")
        if not 0 <= leeway_seconds <= 60:
            raise ValueError("leeway_seconds must be between 0 and 60")
        self._jwks_provider = jwks_provider
        self._issuer = issuer
        self._audience = audience
        self._leeway_seconds = leeway_seconds

    def verify(self, bearer_token: str) -> TokenClaims | None:
        if (
            not isinstance(bearer_token, str)
            or not bearer_token
            or len(bearer_token) > MAX_TOKEN_LENGTH
        ):
            return None
        try:
            header = jwt.get_unverified_header(bearer_token)
            key_id = header.get("kid")
            algorithm = header.get("alg")
            if (
                not isinstance(key_id, str)
                or not key_id
                or algorithm not in ALLOWED_ALGORITHMS
            ):
                return None

            jwk = self._jwks_provider.get_signing_key(key_id)
            if not isinstance(jwk, Mapping):
                return None
            if jwk.get("kid") != key_id:
                return None
            if jwk.get("alg") not in (None, algorithm):
                return None
            if jwk.get("use") not in (None, "sig"):
                return None
            if jwk.get("key_ops") not in (None, ["verify"]):
                return None

            signing_key = jwt.PyJWK.from_dict(dict(jwk), algorithm=algorithm).key
            claims = jwt.decode(
                bearer_token,
                signing_key,
                algorithms=[algorithm],
                issuer=self._issuer,
                audience=self._audience,
                leeway=self._leeway_seconds,
                options={
                    "require": ["sub", "iss", "aud", "exp", "iat"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
            subject = claims.get("sub")
            issuer = claims.get("iss")
            expires_at = claims.get("exp")
            if (
                not isinstance(subject, str)
                or not subject
                or len(subject) > 120
                or not isinstance(issuer, str)
                or not isinstance(expires_at, int)
                or isinstance(expires_at, bool)
            ):
                return None
            return TokenClaims(
                subject_ref=subject,
                issuer=issuer,
                audience=self._audience,
                expires_at=expires_at,
            )
        except (InvalidTokenError, TypeError, ValueError, KeyError):
            return None
        except Exception:
            # Provider and key parsing failures are intentionally fail-closed.
            return None
