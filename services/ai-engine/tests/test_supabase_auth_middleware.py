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
