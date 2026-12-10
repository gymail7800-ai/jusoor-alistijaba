from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
import jwt

from jusoor_ai_engine.channel_sessions import AuthorizedChannelSession
from jusoor_ai_engine.supabase_auth_middleware import (
    IdentityResolutionDenied, ResolvedIdentity, TrustedIdentityMiddleware,
    VerifiedChannelContext,
)

SUBJECT = str(uuid4())
NOW = datetime.now(timezone.utc)


class VerifierStub:
    def __init__(self, claims=None, error=None):
        self.claims = claims or {
            "sub": SUBJECT, "role": "authenticated", "aud": "authenticated",
            "iss": "https://example.supabase.co/auth/v1",
        }
        self.error = error
        self.tokens = []

    def verify(self, token):
        self.tokens.append(token)
        if self.error:
            raise self.error
        return dict(self.claims)


class ResolverStub:
    def __init__(self, result=None, error=None):
        self.result = result or make_identity()
        self.error = error
        self.calls = []

    def resolve(self, *, subject_ref, channel):
        self.calls.append((subject_ref, channel))
        if self.error:
            raise self.error
        return self.result


def make_channel():
    return VerifiedChannelContext(
        platform="http_bot", bot_ref="synthetic-bot",
        actor_ref_hash="a" * 64, upstream_session_hash="b" * 64,
    )


def make_identity(**overrides):
    session = AuthorizedChannelSession(
        session_ref=str(uuid4()), organization_ref="synthetic-org",
        subject_ref=SUBJECT, binding_ref=str(uuid4()), platform="http_bot",
        bot_ref="synthetic-bot", created_at=NOW, last_activity_at=NOW,
        expires_at=NOW + timedelta(hours=1),
        idle_expires_at=NOW + timedelta(minutes=20),
    )
    values = {
        "organization_ref": "synthetic-org", "membership_role": "field_agent",
        "session": session,
    }
    values.update(overrides)
    return ResolvedIdentity(**values)


def make_client(verifier, resolver, *, include_channel=True):
    app = FastAPI()
    # Starlette inserts newly added middleware at the front. Add the auth
    # middleware first so the simulated trusted channel adapter wraps it.
    app.add_middleware(
        TrustedIdentityMiddleware, verifier=verifier, resolver=resolver
    )
    if include_channel:
        @app.middleware("http")
        async def trusted_channel_adapter(request: Request, call_next):
            # Test-only stand-in for an upstream signature-verifying adapter.
            request.state.verified_channel_context = make_channel()
            return await call_next(request)

    @app.post("/internal/gateway/execute")
    async def protected(request: Request):
        session = getattr(request.state, "authorized_channel_session", None)
        role = getattr(request.state, "verified_membership_role", None)
        return {"session_ref": session.session_ref if session else None, "role": role}

    @app.get("/health")
    async def health():
        return {"ok": True}

    return TestClient(app)


def test_valid_token_attaches_only_server_resolved_identity():
    verifier, resolver = VerifierStub(), ResolverStub()
    response = make_client(verifier, resolver).post(
        "/internal/gateway/execute",
        headers={"Authorization": "Bearer synthetic.jwt.token"},
        json={"role": "system_admin", "subject_ref": "attacker"},
    )
    assert response.status_code == 200
    assert response.json()["session_ref"] == resolver.result.session.session_ref
    assert response.json()["role"] == "field_agent"
    assert resolver.calls[0][0] == SUBJECT
    assert verifier.tokens == ["synthetic.jwt.token"]


def test_missing_bearer_token_is_rejected_before_resolution():
    resolver = ResolverStub()
    response = make_client(VerifierStub(), resolver).post("/internal/gateway/execute")
    assert response.status_code == 401
    assert resolver.calls == []


def test_invalid_jwt_is_rejected_before_resolution():
    resolver = ResolverStub()
    response = make_client(
        VerifierStub(error=jwt.InvalidTokenError("bad signature")), resolver
    ).post("/internal/gateway/execute", headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401
    assert resolver.calls == []


def test_channel_context_must_come_from_trusted_adapter():
    resolver = ResolverStub()
    response = make_client(
        VerifierStub(), resolver, include_channel=False
    ).post(
        "/internal/gateway/execute",
        headers={"Authorization": "Bearer valid"},
        json={"platform": "http_bot", "bot_ref": "spoofed"},
    )
    assert response.status_code == 403
    assert resolver.calls == []


def test_inactive_membership_or_binding_fails_closed():
    resolver = ResolverStub(error=IdentityResolutionDenied())
    response = make_client(VerifierStub(), resolver).post(
        "/internal/gateway/execute", headers={"Authorization": "Bearer valid"}
    )
    assert response.status_code == 403


def test_resolved_subject_must_match_verified_jwt_subject():
    wrong_session = make_identity().session.model_copy(
        update={"subject_ref": str(uuid4())}
    )
    resolver = ResolverStub(result=make_identity(session=wrong_session))
    response = make_client(VerifierStub(), resolver).post(
        "/internal/gateway/execute", headers={"Authorization": "Bearer valid"}
    )
    assert response.status_code == 403


def test_resolved_role_must_be_a_known_membership_role():
    resolver = ResolverStub(result=make_identity(membership_role="super_admin"))
    response = make_client(VerifierStub(), resolver).post(
        "/internal/gateway/execute", headers={"Authorization": "Bearer valid"}
    )
    assert response.status_code == 403


def test_non_protected_routes_do_not_require_identity():
    verifier, resolver = VerifierStub(), ResolverStub()
    response = make_client(verifier, resolver).get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert verifier.tokens == []
    assert resolver.calls == []


class FakeCursor:
    def __init__(self, row):
        self.row = row
        self.statements = []
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def execute(self, query, params=None):
        self.statements.append((query, params))
    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.fake_cursor = FakeCursor(row)
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def cursor(self):
        return self.fake_cursor


class FakeSessionRepository:
    def __init__(self, session=None, error=None):
        self.session = session or make_identity().session
        self.error = error
        self.calls = []
    def authorize_and_touch(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.session


def test_postgres_resolver_requires_active_binding_and_membership_and_creates_session():
    from jusoor_ai_engine.channel_sessions import SessionError
    from jusoor_ai_engine.supabase_auth_middleware import (
        PostgresTrustedIdentityResolver,
    )

    row = (SUBJECT, "synthetic-org", "active", "active", "field_agent")
    connection = FakeConnection(row)
    sessions = FakeSessionRepository()
    resolver = PostgresTrustedIdentityResolver(
        connection_factory=lambda: connection,
        session_repository=sessions,
    )
    resolved = resolver.resolve(subject_ref=SUBJECT, channel=make_channel())
    assert resolved.organization_ref == "synthetic-org"
    assert resolved.membership_role == "field_agent"
    assert resolved.session == sessions.session
    assert connection.fake_cursor.statements[0][0] == "SET ROLE jusoor_channel_session"
    assert sessions.calls[0]["platform"] == "http_bot"
    assert sessions.calls[0]["actor_ref_hash"] == "a" * 64
    assert sessions.calls[0]["upstream_session_hash"] == "b" * 64


def test_postgres_resolver_denies_inactive_membership_or_revoked_binding():
    from jusoor_ai_engine.supabase_auth_middleware import (
        IdentityResolutionDenied, PostgresTrustedIdentityResolver,
    )
    for row in (
        (SUBJECT, "synthetic-org", "active", "suspended", "field_agent"),
        (SUBJECT, "synthetic-org", "revoked", "active", "field_agent"),
    ):
        sessions = FakeSessionRepository()
        resolver = PostgresTrustedIdentityResolver(
            connection_factory=lambda row=row: FakeConnection(row),
            session_repository=sessions,
        )
        try:
            resolver.resolve(subject_ref=SUBJECT, channel=make_channel())
        except IdentityResolutionDenied:
            pass
        else:
            raise AssertionError("inactive identity must be denied")
        assert sessions.calls == []


def test_postgres_resolver_denies_binding_owned_by_another_subject_and_unknown_role():
    from jusoor_ai_engine.supabase_auth_middleware import (
        IdentityResolutionDenied, PostgresTrustedIdentityResolver,
    )
    for row in (
        (str(uuid4()), "synthetic-org", "active", "active", "field_agent"),
        (SUBJECT, "synthetic-org", "active", "active", "super_admin"),
    ):
        sessions = FakeSessionRepository()
        resolver = PostgresTrustedIdentityResolver(
            connection_factory=lambda row=row: FakeConnection(row),
            session_repository=sessions,
        )
        try:
            resolver.resolve(subject_ref=SUBJECT, channel=make_channel())
        except IdentityResolutionDenied:
            pass
        else:
            raise AssertionError("mismatched or unknown identity must be denied")
        assert sessions.calls == []


def test_postgres_resolver_denies_session_repository_failures_closed():
    from jusoor_ai_engine.channel_sessions import SessionError
    from jusoor_ai_engine.supabase_auth_middleware import (
        IdentityResolutionDenied, PostgresTrustedIdentityResolver,
    )
    row = (SUBJECT, "synthetic-org", "active", "active", "field_agent")
    sessions = FakeSessionRepository(error=SessionError("private db detail"))
    resolver = PostgresTrustedIdentityResolver(
        connection_factory=lambda: FakeConnection(row),
        session_repository=sessions,
    )
    try:
        resolver.resolve(subject_ref=SUBJECT, channel=make_channel())
    except IdentityResolutionDenied:
        pass
    else:
        raise AssertionError("session denial must fail closed")


def test_supabase_web_adapter_builds_hmac_context_only_from_verified_jwt():
    from jusoor_ai_engine.channel_sessions import HmacUpstreamSessionHasher
    from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
    from jusoor_ai_engine.supabase_auth_middleware import (
        SupabaseWebChannelAdapterMiddleware,
        TrustedIdentityMiddleware,
    )

    session_id = str(uuid4())
    claims = {
        "sub": SUBJECT,
        "session_id": session_id,
        "role": "authenticated",
        "aud": "authenticated",
        "iss": "https://example.supabase.co/auth/v1",
    }
    session = make_identity().session.model_copy(
        update={"platform": "web", "bot_ref": "jusoor-web"}
    )
    resolver = ResolverStub(result=make_identity(session=session))
    verifier = VerifierStub(claims=claims)

    app = FastAPI()
    # The web adapter is added last and therefore wraps the identity middleware.
    app.add_middleware(
        TrustedIdentityMiddleware, verifier=verifier, resolver=resolver
    )
    app.add_middleware(
        SupabaseWebChannelAdapterMiddleware,
        verifier=verifier,
        actor_hasher=HmacActorHasher(b"actor-hash-test-material-32-bytes!"),
        session_hasher=HmacUpstreamSessionHasher(b"session-hash-test-material-32-bytes!"),
        bot_ref="jusoor-web",
    )

    @app.post("/internal/gateway/execute")
    async def protected(request: Request):
        return {
            "platform": request.state.verified_channel_context.platform,
            "subject": request.state.verified_subject_ref,
            "role": request.state.verified_membership_role,
        }

    response = TestClient(app).post(
        "/internal/gateway/execute",
        headers={"Authorization": "Bearer signed-by-test-verifier"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "platform": "web",
        "subject": SUBJECT,
        "role": "field_agent",
    }
    channel = resolver.calls[0][1]
    assert channel.actor_ref_hash == HmacActorHasher(
        b"actor-hash-test-material-32-bytes!"
    ).digest("web", "jusoor-web", SUBJECT)
    assert channel.upstream_session_hash == HmacUpstreamSessionHasher(
        b"session-hash-test-material-32-bytes!"
    ).digest("web", "jusoor-web", session_id)


def test_supabase_web_adapter_rejects_missing_bearer_before_identity_resolution():
    from jusoor_ai_engine.channel_sessions import HmacUpstreamSessionHasher
    from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
    from jusoor_ai_engine.supabase_auth_middleware import (
        SupabaseWebChannelAdapterMiddleware,
        TrustedIdentityMiddleware,
    )

    resolver = ResolverStub()
    verifier = VerifierStub()
    app = FastAPI()
    app.add_middleware(TrustedIdentityMiddleware, verifier=verifier, resolver=resolver)
    app.add_middleware(
        SupabaseWebChannelAdapterMiddleware,
        verifier=verifier,
        actor_hasher=HmacActorHasher(b"actor-hash-test-material-32-bytes!"),
        session_hasher=HmacUpstreamSessionHasher(b"session-hash-test-material-32-bytes!"),
        bot_ref="jusoor-web",
    )

    @app.post("/internal/gateway/execute")
    async def protected():
        return {"ok": True}

    response = TestClient(app).post("/internal/gateway/execute")
    assert response.status_code == 401
    assert resolver.calls == []


def test_supabase_jwt_verifier_validates_real_rs256_signature_and_required_session_claim(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from jusoor_ai_engine import supabase_auth_middleware as auth

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class SigningKey:
        key = public_key

    class JwksStub:
        def __init__(self, url, **kwargs):
            assert url == "https://example.supabase.co/auth/v1/keys"
        def get_signing_key_from_jwt(self, token):
            return SigningKey()

    monkeypatch.setattr(auth.jwt, "PyJWKClient", JwksStub)
    verifier = auth.SupabaseJwtVerifier(
        issuer="https://example.supabase.co/auth/v1",
        jwks_url="https://example.supabase.co/auth/v1/keys",
    )
    claims = {
        "sub": SUBJECT,
        "session_id": str(uuid4()),
        "iss": "https://example.supabase.co/auth/v1",
        "aud": "authenticated",
        "role": "authenticated",
        "is_anonymous": False,
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=10)).timestamp()),
    }
    token = jwt.encode(claims, private_key, algorithm="RS256")
    verified = verifier.verify(token)
    assert verified["sub"] == SUBJECT
    assert verified["session_id"] == claims["session_id"]


def test_supabase_jwt_verifier_rejects_wrong_audience_role_and_missing_session(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from jusoor_ai_engine import supabase_auth_middleware as auth

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class SigningKey:
        key = public_key

    class JwksStub:
        def __init__(self, url, **kwargs):
            pass
        def get_signing_key_from_jwt(self, token):
            return SigningKey()

    monkeypatch.setattr(auth.jwt, "PyJWKClient", JwksStub)
    verifier = auth.SupabaseJwtVerifier(
        issuer="https://example.supabase.co/auth/v1",
        jwks_url="https://example.supabase.co/auth/v1/keys",
    )
    base = {
        "sub": SUBJECT,
        "session_id": str(uuid4()),
        "iss": "https://example.supabase.co/auth/v1",
        "aud": "authenticated",
        "role": "authenticated",
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=10)).timestamp()),
    }
    invalid_claims = (
        dict(base, aud="anon"),
        dict(base, role="service_role"),
        {key: value for key, value in base.items() if key != "session_id"},
    )
    for claims in invalid_claims:
        token = jwt.encode(claims, private_key, algorithm="RS256")
        try:
            verifier.verify(token)
        except jwt.InvalidTokenError:
            pass
        else:
            raise AssertionError("invalid Supabase token claims must be rejected")


def test_supabase_jwt_verifier_rejects_symmetric_algorithms(monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    from jusoor_ai_engine import supabase_auth_middleware as auth

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class SigningKey:
        key = public_key

    class JwksStub:
        def __init__(self, url, **kwargs):
            pass
        def get_signing_key_from_jwt(self, token):
            return SigningKey()

    monkeypatch.setattr(auth.jwt, "PyJWKClient", JwksStub)
    verifier = auth.SupabaseJwtVerifier(
        issuer="https://example.supabase.co/auth/v1",
        jwks_url="https://example.supabase.co/auth/v1/keys",
    )
    token = jwt.encode({"sub": SUBJECT}, "legacy-secret", algorithm="HS256")
    try:
        verifier.verify(token)
    except jwt.InvalidTokenError:
        pass
    else:
        raise AssertionError("symmetric HS256 tokens must be rejected")
