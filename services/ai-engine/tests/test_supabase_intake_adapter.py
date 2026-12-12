"""Unit tests for supabase_intake_adapter (offline mocking, zero real network calls)."""
from __future__ import annotations

import json
from typing import Any
import urllib.request

import pytest

from jusoor_ai_engine import supabase_intake_adapter as adapter


class _FakeHTTPResponse:
    def __init__(self, payload: list[dict[str, Any]]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def test_synthetic_only_mode_makes_zero_external_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUPABASE_TRIAGE_MODE", raising=False)
    monkeypatch.setenv("ENABLE_TELEGRAM_DISPATCH", "false")

    def _forbid_urlopen(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("External network call attempted in synthetic_only mode!")

    monkeypatch.setattr(urllib.request, "urlopen", _forbid_urlopen)

    result = adapter.run_supabase_triage()
    assert result["adapter_mode"] == "synthetic_only"
    assert result["pii_included"] is False
    assert result["external_calls"] == 0
    assert result["summary"]["total_cases"] > 0
    for case in result["case_results"]:
        assert case["record_id"].startswith("SYN-")
        assert case["decision"]["requires_human_veto"] is True
        assert case["decision"]["autonomous_execution_allowed"] is False


def test_rest_url_never_queries_request_pii_and_strips_pii_before_triage_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_TRIAGE_MODE", "read_only_non_pii")
    monkeypatch.setenv("JUSOOR_SB_URL", "http://localhost:54321")
    monkeypatch.setenv("JUSOOR_SB_SERVICE_KEY", "test-service-key")
    monkeypatch.setenv("ENABLE_TELEGRAM_DISPATCH", "false")

    captured_requests: list[urllib.request.Request] = []
    mock_rows = [
        {
            "id": "101",
            "tracking_code": "JSR-2026-101",
            "status": "pending",
            "governorate": "Marib",
            "district": "Al-Wadi",
            "camp": "Al-Jufainah",
            "housing_type": "tent",
            "priority_level": "high",
            "created_at": "2026-12-12T08:00:00Z",
            "request_needs": [{"category": "food", "urgency": "high"}],
            # Injected PII fields that must be stripped before triage_runner
            "head_name": "Fulana Al-Fulani",
            "phone": "+967777000111",
            "email": "private@example.org",
        }
    ]

    def _fake_urlopen(req: urllib.request.Request, timeout: int = 15) -> _FakeHTTPResponse:
        captured_requests.append(req)
        return _FakeHTTPResponse(mock_rows)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    passed_to_runner: list[dict[str, Any]] = []
    original_runner = adapter.run_autonomous_triage

    def _spy_runner(records: Any = None) -> dict[str, Any]:
        assert records is not None
        passed_to_runner.extend(records)
        return original_runner(records=records)

    monkeypatch.setattr(adapter, "run_autonomous_triage", _spy_runner)

    result = adapter.run_supabase_triage()

    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.get_method() == "GET"
    assert "/rest/v1/registration_requests" in req.full_url
    assert f"select={adapter.ALLOWED_SELECT_FIELDS}" in req.full_url
    assert "request_pii" not in req.full_url.lower()

    assert len(passed_to_runner) == 1
    sanitized = passed_to_runner[0]
    for pii_key in ("head_name", "phone", "email", "name", "full_name", "national_id"):
        assert pii_key not in sanitized

    serialized = json.dumps(result, ensure_ascii=False)
    assert "Fulana Al-Fulani" not in serialized
    assert "+967777000111" not in serialized
    assert "private@example.org" not in serialized


def test_forbidden_request_pii_table_is_blocked() -> None:
    with pytest.raises(ValueError, match="request_pii"):
        adapter.assert_no_forbidden_table("http://localhost:54321/rest/v1/request_pii")

    with pytest.raises(ValueError, match="request_pii"):
        adapter.build_non_pii_rest_url("http://localhost:54321/request_pii")


def test_registration_requests_convert_to_valid_triage_with_human_veto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_TRIAGE_MODE", "read_only_non_pii")
    monkeypatch.setenv("JUSOOR_SB_URL", "http://localhost:54321")
    monkeypatch.setenv("JUSOOR_SB_SERVICE_KEY", "test-service-key")
    monkeypatch.setenv("ENABLE_TELEGRAM_DISPATCH", "false")

    mock_rows = [
        {
            "id": "201",
            "tracking_code": "JSR-2026-201",
            "status": "pending",
            "governorate": "Marib",
            "district": "City",
            "camp": "Camp-A",
            "housing_type": "shelter",
            "priority_level": "critical",
            "created_at": "2026-12-12T09:00:00Z",
            "request_needs": [{"category": "medical", "urgency": "critical"}],
        },
        {
            "id": "202",
            "tracking_code": "JSR-2026-202",
            "status": "pending",
            "governorate": "",
            "district": "",
            "camp": "",
            "housing_type": "",
            "priority_level": "low",
            "created_at": "2026-12-12T09:05:00Z",
            "request_needs": [{"category": "cash", "urgency": "low"}],
        },
    ]

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=15: _FakeHTTPResponse(mock_rows),
    )

    result = adapter.run_supabase_triage()
    assert result["adapter_mode"] == "read_only_non_pii"
    assert result["summary"]["total_cases"] == 2
    assert len(result["summary"]["incomplete_cases"]) == 1
    assert result["summary"]["incomplete_cases"][0]["record_id"] == "SYN-JSR-2026-202"

    assert len(result["case_results"]) == 2
    for case in result["case_results"]:
        assert case["record_id"].startswith("SYN-")
        assert case["decision"]["requires_human_veto"] is True
        assert case["decision"]["autonomous_execution_allowed"] is False

    assert len(result["summary"]["human_veto_cases"]) == 2
    for veto in result["summary"]["human_veto_cases"]:
        assert veto["requires_human_veto"] is True
        assert veto["autonomous_execution_allowed"] is False
