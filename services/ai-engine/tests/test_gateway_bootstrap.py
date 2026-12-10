from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.channel_sessions import (
    AuthorizedChannelSession,
    HmacUpstreamSessionHasher,
)
from jusoor_ai_engine.gateway_bootstrap import (
    GatewayRuntimeDependencies,
    mount_gateway_runtime,
)
from jusoor_ai_engine.gateway_execution import ExecutionResult
from jusoor_ai_engine.gateway_policy import GatewayDecision
from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
from jusoor_ai_engine.supabase_auth_middleware import ResolvedIdentity


NOW = datetime.now(timezone.utc)
SUBJECT = str(uuid4())
SESSION_ID = str(uuid4())


class Verifier:
    def verify(self, token):
        if token != "synthetic-valid-token":
            raise ValueError("invalid token")
        return {
            "sub": SUBJECT,
            "session_id": SESSION_ID,
            "role": "authenticated",
            "aud": "authenticated",
            "iss": "https://example-project.supabase.co/auth/v1",
        }


def make_session():
    return AuthorizedChannelSession(
        session_ref=str(uuid4()),
        organization_ref="synthetic-org",
        subject_ref=SUBJECT,
        binding_ref=str(uuid4()),
        platform="web",
        bot_ref="jusoor-web",
        created_at=NOW,
        last_activity_at=NOW,
        expires_at=NOW + timedelta(hours=1),
        idle_expires_at=NOW + timedelta(minutes=20),
    )


class Resolver:
    def __init__(self):
        self.session = make_session()
        self.calls = []

    def resolve(self, *, subject_ref, channel):
        self.calls.append((subject_ref, channel))
        return ResolvedIdentity(
            organization_ref=self.session.organization_ref,
            membership_role="field_agent",
            session=self.session,
        )


class ExecutionService:
    def __init__(self):
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        return ExecutionResult(
            executed=False,
            reason="human_approval_required",
            decision=GatewayDecision(
                allowed=False,
                reason="human_approval_required",
                requires_human_approval=True,
            ),
        )


def runtime():
    resolver = Resolver()
    execution = ExecutionService()
    return GatewayRuntimeDependencies(
        verifier=Verifier(),
        resolver=resolver,
        actor_hasher=HmacActorHasher(b"actor-runtime-test-key-material-32bytes"),
        session_hasher=HmacUpstreamSessionHasher(
            b"session-runtime-test-key-material-32bytes"
        ),
        bot_ref="jusoor-web",
        execution_service=execution,
    ), resolver, execution


def test_mount_wires_web_jwt_adapter_identity_resolver_and_execution_api():
    dependencies, resolver, execution = runtime()
    app = FastAPI()
    mount_gateway_runtime(app, dependencies)
    client = TestClient(app)

    denied = client.post(
        "/internal/gateway/execute",
        json={
            "intent": {
                "organization_ref": "synthetic-org",
                "action": "submit_for_verification",
                "record_ref": "synthetic-record-001",
            },
            "message_text": "Submit synthetic test record",
        },
    )
    assert denied.status_code == 401
    assert resolver.calls == []
    assert execution.calls == []

    accepted = client.post(
        "/internal/gateway/execute",
        headers={"Authorization": "Bearer synthetic-valid-token"},
        json={
            "intent": {
                "organization_ref": "synthetic-org",
                "action": "submit_for_verification",
                "record_ref": "synthetic-record-001",
            },
            "message_text": "Submit synthetic test record",
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["reason"] == "human_approval_required"
    assert accepted.json()["requires_human_approval"] is True
    assert len(resolver.calls) == 1
    assert resolver.calls[0][0] == SUBJECT
    assert resolver.calls[0][1].platform == "web"
    assert len(execution.calls) == 1
    assert execution.calls[0]["session"] == resolver.session


def test_runtime_factory_mounting_is_not_implicitly_enabled():
    from jusoor_ai_engine.config import Settings
    from jusoor_ai_engine.main import create_app

    dependencies, _, _ = runtime()
    try:
        create_app(Settings(), gateway_runtime=dependencies)
    except ValueError as exc:
        assert "gateway_enabled is false" in str(exc)
    else:
        raise AssertionError("gateway must remain disabled unless explicitly enabled")


def test_runtime_bundle_rejects_missing_trusted_interfaces():
    import pytest
    from jusoor_ai_engine.gateway_bootstrap import validate_gateway_runtime

    dependencies, _, _ = runtime()
    invalid = GatewayRuntimeDependencies(
        verifier=object(),
        resolver=dependencies.resolver,
        actor_hasher=dependencies.actor_hasher,
        session_hasher=dependencies.session_hasher,
        bot_ref=dependencies.bot_ref,
        execution_service=dependencies.execution_service,
    )
    with pytest.raises(TypeError, match="JWT verifier"):
        validate_gateway_runtime(invalid)
