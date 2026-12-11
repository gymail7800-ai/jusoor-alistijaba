from fastapi.testclient import TestClient

from jusoor_ai_engine.config import Settings
from jusoor_ai_engine.main import create_app

TOKEN = "synthetic-humanitarian-test-token"


def client_for(settings=None):
    return TestClient(create_app(settings or Settings(enabled=True, mode="mock", api_token=TOKEN)))


def headers():
    return {"Authorization": f"Bearer {TOKEN}"}


def test_humanitarian_demo_requires_authentication():
    response = client_for().get("/v1/humanitarian/demo/overview")
    assert response.status_code == 401


def test_humanitarian_demo_contains_only_synthetic_non_persistent_fixtures():
    response = client_for().get("/v1/humanitarian/demo/overview", headers=headers())
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "synthetic_demo"
    assert data["real_person_data"] is False
    assert data["persistence_enabled"] is False
    assert data["external_actions_performed"] is False
    assert data["automated_eligibility_decisions"] is False
    assert data["human_review_required"] is True
    assert data["case_count"] == 2
    assert all(case["record_type"] == "synthetic" for case in data["cases"])
    assert all(case["consent"]["real_data"] is False for case in data["cases"])
    assert all(not referral["sent"] for case in data["cases"] for referral in case["referrals"])
    assert all(not item["delivered"] for case in data["cases"] for item in case["assistance"])


def test_humanitarian_demo_case_lookup_is_limited_to_fixture_ids():
    client = client_for()
    found = client.get("/v1/humanitarian/demo/cases/DEMO-ADN-0001", headers=headers())
    missing = client.get("/v1/humanitarian/demo/cases/REAL-123", headers=headers())
    assert found.status_code == 200
    assert found.json()["case_id"] == "DEMO-ADN-0001"
    assert missing.status_code == 404


def test_humanitarian_demo_obeys_engine_disabled_gate():
    disabled = Settings(enabled=False, mode="mock", api_token=TOKEN)
    response = client_for(disabled).get("/v1/humanitarian/demo/overview", headers=headers())
    assert response.status_code == 423


def test_humanitarian_demo_rejects_non_mock_mode():
    live = Settings(enabled=True, mode="crewai", api_token=TOKEN)
    response = client_for(live).get("/v1/humanitarian/demo/overview", headers=headers())
    assert response.status_code == 409
