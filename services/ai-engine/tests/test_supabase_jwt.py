import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from jusoor_ai_engine.supabase_jwt import SupabaseJWTVerifier


ISSUER = "https://example-project.supabase.co/auth/v1"
AUDIENCE = "authenticated"


class StaticJwks:
    def __init__(self, jwk):
        self.jwk = jwk
        self.requested_kids = []

    def get_signing_key(self, key_id):
        self.requested_kids.append(key_id)
        if self.jwk and self.jwk.get("kid") == key_id:
            return self.jwk
        return None


@pytest.fixture
def keypair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key())
    import json
    jwk = json.loads(public_jwk)
    jwk.update({"kid": "test-key-1", "alg": "RS256", "use": "sig", "key_ops": ["verify"]})
    return private, jwk


def token(private, **overrides):
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private, algorithm="RS256", headers={"kid": "test-key-1"})


def verifier(jwk):
    return SupabaseJWTVerifier(
        jwks_provider=StaticJwks(jwk), issuer=ISSUER, audience=AUDIENCE
    )


def test_valid_supabase_asymmetric_jwt_returns_minimal_verified_claims(keypair):
    private, jwk = keypair
    result = verifier(jwk).verify(token(private))
    assert result is not None
    assert result.subject_ref == "user-123"
    assert result.issuer == ISSUER
    assert result.audience == AUDIENCE


@pytest.mark.parametrize("overrides", [
    {"iss": "https://attacker.invalid/auth/v1"},
    {"aud": "other-audience"},
    {"exp": int(time.time()) - 30},
    {"sub": ""},
])
def test_invalid_required_claims_are_rejected(keypair, overrides):
    private, jwk = keypair
    assert verifier(jwk).verify(token(private, **overrides)) is None


def test_wrong_signature_is_rejected(keypair):
    _, jwk = keypair
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert verifier(jwk).verify(token(other)) is None


def test_unknown_kid_is_rejected(keypair):
    private, jwk = keypair
    wrong = dict(jwk, kid="different-key")
    assert verifier(wrong).verify(token(private)) is None


def test_algorithm_confusion_and_hmac_are_rejected(keypair):
    private, jwk = keypair
    hmac_token = jwt.encode(
        {"sub": "user-123", "iss": ISSUER, "aud": AUDIENCE,
         "iat": int(time.time()), "exp": int(time.time()) + 300},
        "attacker-controlled-secret-material-32bytes", algorithm="HS256",
        headers={"kid": "test-key-1"},
    )
    assert verifier(jwk).verify(hmac_token) is None


def test_jwk_for_encryption_is_rejected(keypair):
    private, jwk = keypair
    assert verifier(dict(jwk, use="enc")).verify(token(private)) is None


def test_jwk_algorithm_mismatch_is_rejected(keypair):
    private, jwk = keypair
    assert verifier(dict(jwk, alg="ES256")).verify(token(private)) is None


@pytest.mark.parametrize("bad_token", ["", "not-a-jwt", "x" * 17000, None])
def test_malformed_empty_or_oversized_tokens_are_rejected(keypair, bad_token):
    _, jwk = keypair
    assert verifier(jwk).verify(bad_token) is None


def test_missing_jwks_key_is_rejected(keypair):
    private, jwk = keypair
    assert verifier(None).verify(token(private)) is None


def test_provider_exception_fails_closed(keypair):
    private, jwk = keypair
    class BrokenProvider:
        def get_signing_key(self, key_id):
            raise RuntimeError("private JWKS failure")
    service = SupabaseJWTVerifier(
        jwks_provider=BrokenProvider(), issuer=ISSUER, audience=AUDIENCE
    )
    assert service.verify(token(private)) is None


def test_wrong_issuer_configuration_does_not_accept_token(keypair):
    private, jwk = keypair
    service = SupabaseJWTVerifier(
        jwks_provider=StaticJwks(jwk),
        issuer="https://different-project.supabase.co/auth/v1",
        audience=AUDIENCE,
    )
    assert service.verify(token(private)) is None


def test_invalid_leeway_configuration_is_rejected(keypair):
    _, jwk = keypair
    with pytest.raises(ValueError):
        SupabaseJWTVerifier(
            jwks_provider=StaticJwks(jwk), issuer=ISSUER,
            audience=AUDIENCE, leeway_seconds=300,
        )
