import io
from urllib.error import HTTPError

import pytest

import jusoor_ai_engine.supabase_jwks_http as http_module
from jusoor_ai_engine.supabase_jwks_http import SupabaseJWKSHTTPFetcher

ISSUER = "https://example-project.supabase.co/auth/v1"
URL = ISSUER + "/.well-known/jwks.json"


class FakeResponse(io.BytesIO):
    status = 200
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = headers or {"Content-Type": "application/json"}


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.calls = []
    def open(self, request, timeout):
        self.calls.append((request, timeout))
        return self.response


def test_fetcher_uses_fixed_issuer_url_and_bounded_https_request(monkeypatch):
    opener = FakeOpener(FakeResponse(b'{"keys":[{"kid":"k1"}]}'))
    handlers = []
    def build(*items):
        handlers.extend(items)
        return opener
    monkeypatch.setattr(http_module, "build_opener", build)
    fetcher = SupabaseJWKSHTTPFetcher(ISSUER, timeout_seconds=2.5)
    assert fetcher(URL) == {"keys": [{"kid": "k1"}]}
    request, timeout = opener.calls[0]
    assert request.full_url == URL
    assert request.get_method() == "GET"
    assert request.get_header("Accept") == "application/json"
    assert timeout == 2.5
    assert any(isinstance(item, http_module.HTTPSHandler) for item in handlers)
    assert any(isinstance(item, http_module._RejectRedirects) for item in handlers)


def test_fetcher_rejects_any_url_other_than_configured_jwks(monkeypatch):
    opener = FakeOpener(FakeResponse(b'{"keys":[]}'))
    monkeypatch.setattr(http_module, "build_opener", lambda *args: opener)
    fetcher = SupabaseJWKSHTTPFetcher(ISSUER)
    with pytest.raises(ValueError):
        fetcher("https://attacker.invalid/keys.json")
    assert opener.calls == []


def test_fetcher_rejects_non_json_and_oversized_responses(monkeypatch):
    non_json = FakeOpener(FakeResponse(b"{}", {"Content-Type": "text/plain"}))
    monkeypatch.setattr(http_module, "build_opener", lambda *args: non_json)
    with pytest.raises(RuntimeError, match="not JSON"):
        SupabaseJWKSHTTPFetcher(ISSUER)(URL)

    large = FakeOpener(FakeResponse(b"x" * 2048))
    monkeypatch.setattr(http_module, "build_opener", lambda *args: large)
    fetcher = SupabaseJWKSHTTPFetcher(ISSUER, max_response_bytes=1024)
    with pytest.raises(RuntimeError, match="size limit"):
        fetcher(URL)


def test_fetcher_rejects_redirects_or_http_failures(monkeypatch):
    class RedirectingOpener:
        def open(self, request, timeout):
            raise HTTPError(URL, 302, "redirect", {}, None)
    monkeypatch.setattr(http_module, "build_opener", lambda *args: RedirectingOpener())
    with pytest.raises(RuntimeError, match="fetch failed"):
        SupabaseJWKSHTTPFetcher(ISSUER)(URL)
