"""Small standard-library HTTPS fetcher for a fixed Supabase JWKS URL."""
from __future__ import annotations

import json
import ssl
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import (
    HTTPSHandler,
    HTTPRedirectHandler,
    Request,
    build_opener,
)

from .supabase_jwks_provider import jwks_url_for_issuer


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class SupabaseJWKSHTTPFetcher:
    """Fetch only the issuer-derived URL, with TLS verification and bounded I/O."""

    def __init__(
        self,
        issuer: str,
        *,
        timeout_seconds: float = 3.0,
        max_response_bytes: int = 65_536,
    ) -> None:
        if not 0.5 <= timeout_seconds <= 5:
            raise ValueError("JWKS timeout must be between 0.5 and 5 seconds")
        if not 1_024 <= max_response_bytes <= 65_536:
            raise ValueError("JWKS response limit must be between 1KB and 64KB")
        self.url = jwks_url_for_issuer(issuer)
        self._timeout = timeout_seconds
        self._max_bytes = max_response_bytes
        self._opener = build_opener(
            HTTPSHandler(context=ssl.create_default_context()),
            _RejectRedirects(),
        )

    def __call__(self, requested_url: str) -> Mapping[str, Any]:
        if requested_url != self.url:
            raise ValueError("JWKS fetch URL does not match configured issuer")
        request = Request(
            self.url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Jusoor-Gateway-JWKS/0.1",
            },
            method="GET",
        )
        try:
            response = self._opener.open(request, timeout=self._timeout)
        except (HTTPError, URLError, TimeoutError, OSError):
            raise RuntimeError("Supabase JWKS fetch failed") from None

        with response:
            if getattr(response, "status", None) != 200:
                raise RuntimeError("Supabase JWKS returned a non-success status")
            content_type = response.headers.get("Content-Type", "")
            if "application/json" not in content_type.lower():
                raise RuntimeError("Supabase JWKS response was not JSON")
            content_length = response.headers.get("Content-Length")
            if content_length:
                try:
                    if int(content_length) > self._max_bytes:
                        raise RuntimeError("Supabase JWKS response exceeded size limit")
                except ValueError:
                    raise RuntimeError("Supabase JWKS content length was invalid") from None
            raw = response.read(self._max_bytes + 1)
            if len(raw) > self._max_bytes:
                raise RuntimeError("Supabase JWKS response exceeded size limit")

        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("Supabase JWKS response was invalid JSON") from None
        if not isinstance(parsed, Mapping):
            raise RuntimeError("Supabase JWKS response must be an object")
        return parsed
