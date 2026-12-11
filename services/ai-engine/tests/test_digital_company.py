from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.digital_company import CompanyPlanRequest, build_company_plan
from jusoor_ai_engine.main import create_app


TOKEN = "synthetic-company-test-token"


def test_company_plan_has_six_specialist_departments_and_quality_gate():
    result = build_company_plan(
        CompanyPlanRequest(
            objective="Prepare a safe synthetic pilot for a digital response team",
            work_type="operations",
        )
    )

    assert result.status == "simulated"
    assert result.coordinator == "digital_ceo"
    assert len(result.assignments) == 6
    assert result.assignments[-1].agent_id == "qa_compliance"
    assert result.quality_gate == "qa_compliance"
    assert [item.sequence for item in result.assignments] == [1, 2, 3, 4, 5, 6]
    assert all(item.status == "planned" for item in result.assignments)
    assert all(item.can_mutate_records is False for item in result.assignments)
    assert all(item.can_contact_people is False for item in result.assignments)
    assert all(item.can_call_external_services is False for item in result.assignments)
    assert result.requires_human_approval is True
    assert result.external_actions_performed is False
    assert result.records_written is False
    assert result.execution_mode == "deterministic_mock"


def test_company_plan_rejects_unknown_fields_and_invalid_work_types():
    with pytest.raises(ValidationError):
        CompanyPlanRequest(
            objective="Prepare a synthetic report",
            work_type="finance",
        )
    with pytest.raises(ValidationError):
        CompanyPlanRequest(
            objective="Prepare a synthetic report",
            administrator=True,
        )


def test_company_plan_api_requires_token_and_enabled_mock_mode():
    settings = Settings(enabled=True, mode="mock", api_token=TOKEN)
    client = TestClient(create_app(settings))
    payload = {
        "objective": "Plan a synthetic multi-agent company pilot",
        "work_type": "operations",
    }

    missing = client.post("/v1/company/plan", json=payload)
    invalid = client.post(
        "/v1/company/plan",
        headers={"Authorization": "Bearer wrong-token"},
        json=payload,
    )
    valid = client.post(
        "/v1/company/plan",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json=payload,
    )

    assert missing.status_code == 401
    assert invalid.status_code == 401
    assert valid.status_code == 200
    assert valid.json()["status"] == "simulated"
    assert len(valid.json()["assignments"]) == 6
    assert valid.json()["records_written"] is False


def test_company_plan_api_is_disabled_when_engine_is_disabled():
    settings = Settings(enabled=False, mode="mock", api_token=TOKEN)
    client = TestClient(create_app(settings))
    response = client.post(
        "/v1/company/plan",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"objective": "Plan a synthetic operations exercise"},
    )
    assert response.status_code == 423


def test_company_plan_api_rejects_non_mock_mode():
    settings = Settings(enabled=True, mode="crewai", api_token=TOKEN)
    client = TestClient(create_app(settings))
    response = client.post(
        "/v1/company/plan",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"objective": "Plan a synthetic operations exercise"},
    )
    assert response.status_code == 409
    assert "deterministic mock mode" in response.json()["detail"]
