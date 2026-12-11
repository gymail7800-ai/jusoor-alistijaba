import pytest

from jusoor_ai_engine import supabase_auth


class FakeSigningKey:
    key = "verified-public-key"


class FakeJwks:
    def __init__(self, url):
        self.url = url
        self.lookups = 0

    def get_signing_key_from_jwt(self, token):
        self.lookups += 1
        return FakeSigningKey()


def test_project_url_must_be_https_origin():
    with pytest.raises(ValueError):
        supabase_auth.SupabaseJWTVerifier("http://example.supabase.co")
    with pytest.raises(ValueError):
        supabase_auth.SupabaseJWTVerifier("https://example.supabase.co/path")


def test_verifier_uses_project_jwks_and_exact_issuer(monkeypatch):
    captured = {}
    jwks = FakeJwks

    def make_jwks(url):
        captured["url"] = url
        return jwks(url)

    def fake_header(token):
        return {"alg": "ES256", "kid": "key-1", "typ": "JWT"}

    def fake_decode(token, key, **kwargs):
        captured["decode"] = kwargs
        captured["key"] = key
        return {
            "sub": "00000000-0000-4000-8000-000000000001",
            "iss": "https://example.supabase.co/auth/v1",
            "aud": "authenticated",
            "exp": 9999999999,
        }

    monkeypatch.setattr(supabase_auth, "PyJWKClient", make_jwks)
    monkeypatch.setattr(supabase_auth.jwt, "get_unverified_header", fake_header)
    monkeypatch.setattr(supabase_auth.jwt, "decode", fake_decode)

    verifier = supabase_auth.SupabaseJWTVerifier("https://example.supabase.co")
    claims = verifier.verify_bearer_token("signed-token")

    assert captured["url"] == "https://example.supabase.co/auth/v1/.well-known/jwks.json"
    assert captured["decode"]["issuer"] == "https://example.supabase.co/auth/v1"
    assert captured["decode"]["audience"] == "authenticated"
    assert set(captured["decode"]["algorithms"]) == {"ES256", "RS256"}
    assert captured["decode"]["options"]["require"] == ["exp", "iss", "sub", "aud"]
    assert claims["sub"] == "00000000-0000-4000-8000-000000000001"


def test_verifier_rejects_hs256_before_key_lookup(monkeypatch):
    class NoLookup:
        def __init__(self, url):
            pass

        def get_signing_key_from_jwt(self, token):
            pytest.fail("JWKS lookup must not happen for HS256")

    monkeypatch.setattr(supabase_auth, "PyJWKClient", NoLookup)
    monkeypatch.setattr(
        supabase_auth.jwt, "get_unverified_header",
        lambda token: {"alg": "HS256", "kid": "legacy"},
    )
    verifier = supabase_auth.SupabaseJWTVerifier("https://example.supabase.co")
    with pytest.raises(ValueError, match="Unsupported"):
        verifier.verify_bearer_token("symmetric-token")


def test_verifier_requires_kid(monkeypatch):
    monkeypatch.setattr(supabase_auth, "PyJWKClient", lambda url: FakeJwks(url))
    monkeypatch.setattr(
        supabase_auth.jwt, "get_unverified_header",
        lambda token: {"alg": "ES256"},
    )
    verifier = supabase_auth.SupabaseJWTVerifier("https://example.supabase.co")
    with pytest.raises(ValueError, match="key identifier"):
        verifier.verify_bearer_token("missing-kid")
