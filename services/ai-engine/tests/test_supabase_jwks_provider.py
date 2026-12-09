import pytest

from jusoor_ai_engine.supabase_jwks_provider import (
    JwksConfigurationError,
    SupabaseJWKSProvider,
    jwks_url_for_issuer,
)

ISSUER = "https://example-project.supabase.co/auth/v1"


def test_issuer_derives_only_exact_supabase_jwks_endpoint():
    assert jwks_url_for_issuer(ISSUER) == (
        "https://example-project.supabase.co/auth/v1/.well-known/jwks.json"
    )


@pytest.mark.parametrize("issuer", [
    "http://example-project.supabase.co/auth/v1",
    "https://example-project.supabase.co.evil.invalid/auth/v1",
    "https://example-project.supabase.co:443/auth/v1",
    "https://user@example-project.supabase.co/auth/v1",
    "https://example-project.supabase.co/auth/v1?next=https://evil.invalid",
    "https://example-project.supabase.co/",
    "https://supabase.co/auth/v1",
])
def test_untrusted_issuer_forms_are_rejected(issuer):
    with pytest.raises(JwksConfigurationError):
        jwks_url_for_issuer(issuer)


def test_cache_fetches_once_and_expires_at_configured_ttl():
    now = [100.0]
    calls = []
    key = {"kid": "k1", "kty": "RSA", "alg": "RS256", "use": "sig", "n": "abc", "e": "AQAB"}
    provider = SupabaseJWKSProvider(
        issuer=ISSUER, fetch_json=lambda url: calls.append(url) or {"keys": [key]},
        ttl_seconds=600, clock=lambda: now[0],
    )
    assert provider.get_signing_key("k1") == key
    assert provider.get_signing_key("k1") == key
    assert len(calls) == 1
    now[0] = 700.1
    assert provider.get_signing_key("k1") == key
    assert len(calls) == 2


def test_unknown_kid_triggers_at_most_one_early_refresh_per_cooldown():
    now = [10.0]
    calls = []
    provider = SupabaseJWKSProvider(
        issuer=ISSUER,
        fetch_json=lambda url: calls.append(url) or {"keys": [{"kid": "known", "kty": "RSA"}]},
        clock=lambda: now[0],
    )
    assert provider.get_signing_key("unknown") is None
    assert provider.get_signing_key("unknown") is None
    assert len(calls) == 1
    now[0] += 31
    assert provider.get_signing_key("unknown") is None
    assert len(calls) == 2


def test_failed_refresh_never_uses_stale_key():
    now = [0.0]
    responses = [{"keys": [{"kid": "k1", "kty": "RSA"}]}, RuntimeError("network secret")]
    def fetch(_):
        value = responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value
    provider = SupabaseJWKSProvider(issuer=ISSUER, fetch_json=fetch, clock=lambda: now[0])
    assert provider.get_signing_key("k1") is not None
    now[0] = 601
    assert provider.get_signing_key("k1") is None


def test_private_or_duplicate_keys_in_jwks_document_are_rejected():
    private = {"kid": "k1", "kty": "RSA", "d": "private"}
    provider = SupabaseJWKSProvider(
        issuer=ISSUER, fetch_json=lambda _: {"keys": [private]}
    )
    assert provider.get_signing_key("k1") is None
    duplicate = {"kid": "same", "kty": "RSA"}
    provider = SupabaseJWKSProvider(
        issuer=ISSUER, fetch_json=lambda _: {"keys": [duplicate, duplicate]}
    )
    assert provider.get_signing_key("same") is None


def test_cache_ttl_cannot_exceed_ten_minutes():
    with pytest.raises(ValueError):
        SupabaseJWKSProvider(
            issuer=ISSUER, fetch_json=lambda _: {"keys": []}, ttl_seconds=601
        )
