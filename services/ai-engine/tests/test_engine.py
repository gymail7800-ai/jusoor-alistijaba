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
