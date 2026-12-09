"""Bounded, fail-closed Supabase JWKS cache.

Network access is deliberately injected. The host application must provide a
TLS-verifying fetcher with a short timeout and redirects disabled. Cached keys
are never used after expiry.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from threading import RLock
from time import monotonic
from typing import Any
from urllib.parse import urlsplit, urlunsplit


class JwksConfigurationError(ValueError):
    pass


def jwks_url_for_issuer(issuer: str) -> str:
    """Derive the standard Supabase Auth JWKS URL from a trusted issuer."""
    if not isinstance(issuer, str) or len(issuer) > 200:
        raise JwksConfigurationError("invalid Supabase issuer")
    parsed = urlsplit(issuer)
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or not host.endswith(".supabase.co")
        or host == "supabase.co"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.netloc != host
        or parsed.path != "/auth/v1"
        or parsed.query
        or parsed.fragment
    ):
        raise JwksConfigurationError("issuer must be an exact HTTPS Supabase project Auth issuer")
    return urlunsplit(("https", host, "/auth/v1/.well-known/jwks.json", "", ""))


class SupabaseJWKSProvider:
    """Thread-safe public-key cache; TTL is capped at Supabase's 10-minute edge cache."""

    _PRIVATE_FIELDS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth", "k"})

    def __init__(
        self,
        *,
        issuer: str,
        fetch_json: Callable[[str], Mapping[str, Any]],
        ttl_seconds: int = 600,
        clock: Callable[[], float] = monotonic,
        unknown_kid_refresh_seconds: int = 30,
    ) -> None:
        if not callable(fetch_json):
            raise TypeError("fetch_json must be an injected callable")
        if not 1 <= ttl_seconds <= 600:
            raise ValueError("JWKS cache TTL must be between 1 and 600 seconds")
        if not 5 <= unknown_kid_refresh_seconds <= 60:
            raise ValueError("unknown-kid refresh interval must be between 5 and 60 seconds")
        self.url = jwks_url_for_issuer(issuer)
        self._fetch_json = fetch_json
        self._ttl = ttl_seconds
        self._clock = clock
        self._unknown_refresh = unknown_kid_refresh_seconds
        self._keys: dict[str, dict[str, Any]] = {}
        self._expires_at = 0.0
        self._last_refresh_at = float("-inf")
        self._lock = RLock()

    def _refresh(self, now: float) -> bool:
        try:
            document = self._fetch_json(self.url)
            if not isinstance(document, Mapping):
                raise ValueError("invalid JWKS document")
            raw_keys = document.get("keys")
            if not isinstance(raw_keys, list) or not 1 <= len(raw_keys) <= 50:
                raise ValueError("invalid JWKS key list")
            new_keys: dict[str, dict[str, Any]] = {}
            for raw in raw_keys:
                if not isinstance(raw, Mapping):
                    raise ValueError("invalid JWK")
                key = dict(raw)
                kid = key.get("kid")
                if (
                    not isinstance(kid, str) or not kid or len(kid) > 256
                    or self._PRIVATE_FIELDS.intersection(key)
                    or kid in new_keys
                ):
                    raise ValueError("invalid or duplicate public JWK")
                new_keys[kid] = key
        except Exception:
            # Do not fall back to stale signing keys when refresh fails.
            self._keys = {}
            self._expires_at = 0.0
            self._last_refresh_at = now
            return False

        self._keys = new_keys
        self._expires_at = now + self._ttl
        self._last_refresh_at = now
        return True

    def get_signing_key(self, key_id: str) -> Mapping[str, object] | None:
        if not isinstance(key_id, str) or not key_id or len(key_id) > 256:
            return None
        with self._lock:
            now = self._clock()
            if now >= self._expires_at:
                if not self._refresh(now):
                    return None
            key = self._keys.get(key_id)
            if key is None and now - self._last_refresh_at >= self._unknown_refresh:
                if not self._refresh(now):
                    return None
                key = self._keys.get(key_id)
            return dict(key) if key is not None else None
