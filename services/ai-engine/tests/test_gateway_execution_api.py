from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.channel_sessions import AuthorizedChannelSession
from jusoor_ai_engine.gateway_execution import ExecutionResult
from jusoor_ai_engine.gateway_execution_api import create_gateway_execution_router
from jusoor_ai_engine.gateway_policy import GatewayDecision


NOW = datetime.now(timezone.utc)


def make_session(**overrides):
    values = {
        "session_ref": str(uuid4()),
        "organization_ref": "org-alpha",
        "subject_ref": "user-alpha",
        "binding_ref": str(uuid4()),
        "platform": "http_bot",
        "bot_ref": "bot-main",
        "created_at": NOW,
        "last_activity_at": NOW,
        "expires_at": NOW + timedelta(hours=1),
        "idle_expires_at": NOW + timedelta(minutes=20),
    }
    values.update(overrides)
    return AuthorizedChannelSession.model_validate(values)


class ExecutionStub:
    def __init__(self, result=None, error=False):
        self.result = result or ExecutionResult(
            executed=False,
            reason="queued_for_execution",
            decision=GatewayDecision(
                allowed=True,
                reason="allowed",
                requires_human_approval=True,
            ),
            output={"private": "must not be returned by this route"},
            execution_ref="synthetic-execution-001",
            idempotency_key="synthetic-idempotency-001",
            execution_status="queued",
        )
        self.error = error
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise RuntimeError("private internal failure")
        return self.result


def client_for(service, session=None):
    app = FastAPI()
    if session is not None:
        @app.middleware("http")
        async def trusted_session_middleware(request, call_next):
            request.state.authorized_channel_session = session
            return await call_next(request)
    app.include_router(create_gateway_execution_router(service))
    return TestClient(app)


def request_body(**intent_overrides):
    intent = {
        "organization_ref": "org-alpha",
        "action": "submit_for_verification",
        "record_ref": "synthetic-record-001",
    }
    intent.update(intent_overrides)
    return {"intent": intent, "message_text": "Submit synthetic test record"}


def test_execution_api_requires_trusted_server_session():
    service = ExecutionStub()
    response = client_for(service).post(
        "/internal/gateway/execute", json=request_body()
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "authorized_channel_session_required"
    assert service.calls == []


def test_execution_api_accepts_intent_but_never_client_identity_or_approval():
    service = ExecutionStub()
    response = client_for(service, make_session()).post(
        "/internal/gateway/execute",
        json={
            **request_body(),
            "role": "system_admin",
            "subject_ref": "attacker",
            "membership_active": True,
            "human_approval_verified": True,
            "record_access_verified": True,
        },
    )
    assert response.status_code == 422
    assert service.calls == []


def test_execution_api_uses_server_session_and_returns_minimal_result():
    service = ExecutionStub()
    trusted_session = make_session()
    response = client_for(service, trusted_session).post(
        "/internal/gateway/execute", json=request_body()
    )
    assert response.status_code == 200
    assert response.json() == {
        "executed": False,
        "reason": "queued_for_execution",
        "allowed": True,
        "decision_reason": "allowed",
        "requires_human_approval": True,
        "execution_ref": "synthetic-execution-001",
        "idempotency_key": "synthetic-idempotency-001",
        "execution_status": "queued",
    }
    assert service.calls[0]["session"] == trusted_session
    assert service.calls[0]["intent"].organization_ref == "org-alpha"
    assert "output" not in response.json()
    assert "private" not in response.text


def test_execution_api_rejects_expired_session_before_service_call():
    service = ExecutionStub()
    expired = make_session(
        expires_at=NOW - timedelta(seconds=1),
        idle_expires_at=NOW + timedelta(minutes=1),
    )
    response = client_for(service, expired).post(
        "/internal/gateway/execute", json=request_body()
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "channel_session_expired"
    assert service.calls == []


def test_execution_api_hides_internal_service_errors():
    service = ExecutionStub(error=True)
    response = client_for(service, make_session()).post(
        "/internal/gateway/execute", json=request_body()
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "gateway_execution_unavailable"}
    assert "private internal failure" not in response.text
