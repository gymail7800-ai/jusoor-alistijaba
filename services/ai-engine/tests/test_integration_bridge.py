from fastapi.testclient import TestClient

import jusoor_ai_engine.main as main_module
import jusoor_ai_engine.bridge as bridge_module
from jusoor_ai_engine.bridge import execute_triage_and_notify, redact_context, redact_pii
from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.contracts import IntegrationTriageRequest, TaskResult


def test_redact_pii_removes_email_phone_and_id():
    sample = "Email user@example.com, phone +967771234567, national ID: AB123456."
    redacted = redact_pii(sample)

    assert "user@example.com" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "+967771234567" not in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "AB123456" not in redacted
    assert "[REDACTED_ID]" in redacted


def test_redact_context_sanitizes_values():
    ctx = {
        "email": "person@domain.org",
        "phone": "0501234567",
        "national_id": "1234567",
        "city": "Marib",
    }
    sanitized = redact_context(ctx)

    assert sanitized["email"] == "[REDACTED_EMAIL]"
    assert sanitized["phone"] == "[REDACTED_PHONE]"
    assert sanitized["national_id"] == "[REDACTED_ID]"
    assert sanitized["city"] == "Marib"


def test_triage_and_notify_rejects_missing_or_invalid_bearer_token(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        Settings(enabled=True, mode="mock", api_token="valid-token"),
    )
    client = TestClient(main_module.app)
    payload = {
        "case_reference": "CASE-001",
        "source_channel": "platform",
        "role": "response",
        "objective": "Triage incoming request safely",
        "context": {},
    }

    resp_missing = client.post("/v1/integrate/triage-and-notify", json=payload)
    assert resp_missing.status_code == 401

    resp_invalid = client.post(
        "/v1/integrate/triage-and-notify",
        json=payload,
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert resp_invalid.status_code == 401


def test_triage_and_notify_mock_mode_enforces_safe_flags(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        Settings(enabled=True, mode="mock", api_token="valid-token"),
    )
    client = TestClient(main_module.app)
    payload = {
        "case_reference": "CASE-002",
        "source_channel": "platform",
        "role": "response",
        "objective": "Triage case and draft notification",
        "context": {"email": "citizen@example.com"},
    }

    resp = client.post(
        "/v1/integrate/triage-and-notify",
        json=payload,
        headers={"Authorization": "Bearer valid-token"},
    )
    assert resp.status_code == 200

    body = resp.json()
    assert body["requires_human_approval"] is True
    assert body["writes_performed"] is False
    assert body["dry_run"] is True


def test_live_bridge_passes_private_settings_to_crewai(monkeypatch):
    settings = Settings(
        enabled=True,
        mode="crewai",
        api_token="test-api-token",
        llm_model="mock-provider-model",
        llm_api_key="test-only-not-a-real-key",
    )
    received = {}

    def fake_run_crewai(task_request, supplied_settings):
        received["settings"] = supplied_settings
        return TaskResult(
            status="completed",
            role=task_request.role,
            summary="Mocked CrewAI result; no provider request was made.",
            requires_human_approval=True,
            writes_performed=False,
        )

    monkeypatch.setattr(bridge_module, "run_crewai", fake_run_crewai)
    request = IntegrationTriageRequest(
        case_reference="CASE-003",
        source_channel="platform",
        role="response",
        objective="Test live adapter configuration forwarding",
        context={},
    )

    result = execute_triage_and_notify(request, settings=settings)

    assert received["settings"] is settings
    assert result.status == "completed"
    assert result.requires_human_approval is True
    assert result.writes_performed is False
    assert result.telegram_draft["sent"] is False
