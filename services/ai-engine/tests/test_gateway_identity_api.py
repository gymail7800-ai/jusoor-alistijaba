from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.gateway_identity_api import (
    TrustedChannelContext,
    create_identity_router,
)
from jusoor_ai_engine.identity_resolver import IdentityResolutionResult, VerifiedIdentity


class RuntimeStub:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def resolve_channel_actor(self, bearer_token, **kwargs):
        self.calls.append((bearer_token, kwargs))
        return self.result


def make_client(runtime, trusted=None):
    app = FastAPI()
    if trusted is not None:
        @app.middleware("http")
        async def trusted_adapter_context(request, call_next):
            request.state.trusted_channel_context = trusted
            return await call_next(request)
    app.include_router(create_identity_router(runtime))
    return TestClient(app)


def resolved():
    return IdentityResolutionResult(
        status="resolved",
        identity=VerifiedIdentity(
            subject_ref="user-123",
            organization_ref="org-123",
            role="field_agent",
        ),
    )


def test_missing_trusted_context_fails_closed():
    runtime = RuntimeStub(resolved())
    response = make_client(runtime).post(
        "/internal/identity/resolve",
        headers={"Authorization": "Bearer valid-token"},
        json={"platform": "telegram", "bot_ref": "bot-1", "actor_ref": "123"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "trusted_channel_context_required"
    assert runtime.calls == []


def test_trusted_context_and_bearer_are_passed_to_runtime():
    trusted = TrustedChannelContext(
        platform="http_bot", bot_ref="bot-main", actor_ref="actor-987",
        selected_organization_ref="org-123",
    )
    runtime = RuntimeStub(resolved())
    response = make_client(runtime, trusted).post(
        "/internal/identity/resolve",
        headers={"Authorization": "Bearer valid-token"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "subject_ref": "user-123",
        "organization_ref": "org-123",
        "role": "field_agent",
        "authentication_method": "supabase_jwt",
        "membership_active": True,
        "channel_binding_verified": True,
    }
    assert runtime.calls == [(
        "valid-token",
        {
            "platform": "http_bot",
            "bot_ref": "bot-main",
            "raw_actor_ref": "actor-987",
            "selected_organization_ref": "org-123",
        },
    )]


def test_client_cannot_override_trusted_channel_or_tenant():
    trusted = TrustedChannelContext(
        platform="telegram", bot_ref="trusted-bot", actor_ref="trusted-actor",
        selected_organization_ref="trusted-org",
    )
    runtime = RuntimeStub(resolved())
    response = make_client(runtime, trusted).post(
        "/internal/identity/resolve?organization_ref=attacker-org",
        headers={"Authorization": "Bearer valid-token", "X-Organization": "attacker-org"},
        json={
            "platform": "web", "bot_ref": "attacker-bot",
            "actor_ref": "attacker-actor", "selected_organization_ref": "attacker-org",
            "role": "system_admin",
        },
    )
    assert response.status_code == 200
    assert runtime.calls[0][1]["platform"] == "telegram"
    assert runtime.calls[0][1]["bot_ref"] == "trusted-bot"
    assert runtime.calls[0][1]["selected_organization_ref"] == "trusted-org"


def test_malformed_or_missing_bearer_is_401():
    trusted = TrustedChannelContext(
        platform="web", bot_ref="web-app", actor_ref="browser-user",
    )
    runtime = RuntimeStub(resolved())
    client = make_client(runtime, trusted)
    for header in (None, "Basic abc", "Bearer", "Bearer token "):
        headers = {} if header is None else {"Authorization": header}
        response = client.post("/internal/identity/resolve", headers=headers)
        assert response.status_code == 401
    assert runtime.calls == []


def test_invalid_token_maps_to_401_without_details():
    trusted = TrustedChannelContext(
        platform="web", bot_ref="web-app", actor_ref="browser-user",
    )
    runtime = RuntimeStub(IdentityResolutionResult(status="invalid_token"))
    response = make_client(runtime, trusted).post(
        "/internal/identity/resolve",
        headers={"Authorization": "Bearer invalid"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_bearer_token"


def test_unresolved_identity_uses_generic_403_and_leaks_no_identifiers():
    trusted = TrustedChannelContext(
        platform="telegram", bot_ref="bot-main", actor_ref="actor-987",
    )
    runtime = RuntimeStub(IdentityResolutionResult(status="binding_mismatch"))
    response = make_client(runtime, trusted).post(
        "/internal/identity/resolve",
        headers={"Authorization": "Bearer valid-token"},
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "identity_not_authorized"}
    assert "actor-987" not in response.text
    assert "valid-token" not in response.text
