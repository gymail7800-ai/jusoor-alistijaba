from fastapi.testclient import TestClient
from jusoor_ai_engine.contracts import TaskRequest
from jusoor_ai_engine.crew_runtime import run_mock
from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.main import app


def test_mock_never_writes():
    result = run_mock(TaskRequest(role="oversight", objective="Review the access policy"))
    assert result.status == "simulated"
    assert result.requires_human_approval is True
    assert result.writes_performed is False


def test_multi_agent_mock_runs_all_stages_without_actions():
    result = run_mock(TaskRequest(role="multi_agent", objective="Review response workflow"))
    assert result.status == "simulated"
    for role in ("executive", "ux", "data", "partnerships", "response", "quality"):
        assert role in result.summary
    assert result.writes_performed is False
    assert result.requires_human_approval is True


def test_live_mode_requires_private_provider_configuration():
    settings = Settings(enabled=True, mode="crewai")
    try:
        settings.validate_live_mode()
    except RuntimeError as exc:
        assert "model and provider key" in str(exc)
    else:
        raise AssertionError("Missing provider configuration must block live mode")


def test_health_is_read_only():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "jusoor-ai-engine"


def test_tasks_require_token_configuration():
    response = TestClient(app).post(
        "/v1/tasks",
        json={"role": "data", "objective": "Review aggregate data quality"},
    )
    assert response.status_code in {401, 503, 423}


def test_contract_rejects_unknown_fields():
    try:
        TaskRequest(role="data", objective="Review aggregate data", admin=True)
    except Exception:
        pass
    else:
        raise AssertionError("Unexpected request fields must be rejected")



def test_http_api_keeps_live_crewai_blocked_without_trusted_classifier(monkeypatch):
    from jusoor_ai_engine import main
    monkeypatch.setattr(
        main, "settings",
        Settings(
            enabled=True, mode="crewai", api_token="synthetic-api-token",
            llm_model="synthetic-test-model", llm_api_key="synthetic-test-key",
        ),
    )
    client = TestClient(main.create_app(main.settings))
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["live_execution_available"] is False
    response = client.post(
        "/v1/tasks",
        headers={"Authorization": "Bearer synthetic-api-token"},
        json={"role": "data", "objective": "Review synthetic aggregate data"},
    )
    assert response.status_code == 503
    assert "trusted server-side data classification" in response.json()["detail"]



def test_task_context_rejects_oversized_values():
    try:
        TaskRequest(
            role="data",
            objective="Review synthetic aggregate data",
            context={"sample": "x" * 2001},
        )
    except Exception:
        pass
    else:
        raise AssertionError("Oversized context must be rejected")


def test_gateway_is_disabled_by_default_and_requires_explicit_runtime_factory(monkeypatch):
    from jusoor_ai_engine.config import Settings

    monkeypatch.delenv("JUSOOR_GATEWAY_ENABLED", raising=False)
    monkeypatch.delenv("JUSOOR_GATEWAY_RUNTIME_FACTORY", raising=False)
    defaults = Settings.from_env()
    assert defaults.gateway_enabled is False
    assert defaults.gateway_runtime_factory == ""

    monkeypatch.setenv("JUSOOR_GATEWAY_ENABLED", "true")
    try:
        Settings.from_env()
    except ValueError as exc:
        assert "JUSOOR_GATEWAY_RUNTIME_FACTORY" in str(exc)
    else:
        raise AssertionError("gateway must fail closed without a runtime factory")


def test_gateway_rejects_invalid_boolean_environment_value(monkeypatch):
    from jusoor_ai_engine.config import Settings

    monkeypatch.setenv("JUSOOR_GATEWAY_ENABLED", "sometimes")
    try:
        Settings.from_env()
    except ValueError as exc:
        assert "true" in str(exc) and "false" in str(exc)
    else:
        raise AssertionError("invalid gateway flag must be rejected")
