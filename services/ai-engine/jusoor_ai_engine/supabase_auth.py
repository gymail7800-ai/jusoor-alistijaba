"""Supabase Auth asymmetric JWT verification for the Jusoor API.

Configure only a trusted project URL. This verifier deliberately rejects HS256
and other symmetric algorithms; use an asymmetric Supabase signing key (ES256
or RS256). No service-role key or JWT secret is needed or accepted here.
"""
from __future__ import annotations

from urllib.parse import urlsplit

import jwt
from jwt import PyJWKClient


class SupabaseJWTVerifier:
    ALGORITHMS = ("ES256", "RS256")
    AUDIENCE = "authenticated"

    def __init__(self, project_url: str, *, audience: str = AUDIENCE) -> None:
        parsed = urlsplit(project_url.rstrip("/"))
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("SUPABASE_URL must be a trusted HTTPS project origin")
        if audience != self.AUDIENCE:
            raise ValueError("Unexpected Supabase access-token audience")
        self.issuer = f"{project_url.rstrip('/')}/auth/v1"
        self.jwks_url = f"{self.issuer}/.well-known/jwks.json"
        self.audience = audience
        self._jwks = PyJWKClient(self.jwks_url)

    def verify_bearer_token(self, token: str) -> dict[str, object]:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Missing bearer token")
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in self.ALGORITHMS:
            raise ValueError("Unsupported JWT signing algorithm")
        if not isinstance(header.get("kid"), str) or not header["kid"]:
            raise ValueError("JWT key identifier is required")
        signing_key = self._jwks.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=list(self.ALGORITHMS),
            audience=self.audience,
            issuer=self.issuer,
            leeway=30,
            options={"require": ["exp", "iss", "sub", "aud"]},
        )
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise ValueError("JWT subject is required")
        return claims
