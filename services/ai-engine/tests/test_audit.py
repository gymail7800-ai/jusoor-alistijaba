import json

from jusoor_ai_engine.audit import emit_audit_event


def test_audit_event_contains_only_allowlisted_metadata(caplog):
    with caplog.at_level("INFO", logger="jusoor_ai_engine.audit"):
        event_id = emit_audit_event(
            event="task_completed",
            role="multi_agent",
            mode="mock",
            status="simulated",
        )

    assert event_id
    record = next(
        line.split("jusoor_audit ", 1)[1]
        for line in caplog.messages
        if "jusoor_audit " in line
    )
    payload = json.loads(record)
    assert payload["event_id"] == event_id
    assert payload["event"] == "task_completed"
    assert payload["role"] == "multi_agent"
    assert payload["mode"] == "mock"
    assert payload["status"] == "simulated"
    assert payload["approval_required"] is True
    assert payload["writes_performed"] is False
    assert "objective" not in payload
    assert "context" not in payload
    assert "api_key" not in payload


def test_task_endpoint_emits_metadata_audit_event(monkeypatch, caplog):
    import jusoor_ai_engine.main as main_module
    from fastapi.testclient import TestClient
    from jusoor_ai_engine.config import Settings
    from jusoor_ai_engine.contracts import TaskResult

    monkeypatch.setattr(
        main_module,
        "settings",
        Settings(enabled=True, mode="mock", api_token="audit-test-token"),
    )
    monkeypatch.setattr(
        main_module,
        "run_mock",
        lambda request: TaskResult(
            status="simulated",
            role=request.role,
            summary="Safe simulated response",
            requires_human_approval=True,
            writes_performed=False,
        ),
    )

    with caplog.at_level("INFO", logger="jusoor_ai_engine.audit"):
        response = TestClient(main_module.app).post(
            "/v1/tasks",
            json={"role": "response", "objective": "Review a sample case"},
            headers={"Authorization": "Bearer audit-test-token"},
        )

    assert response.status_code == 200
    audit_lines = [line for line in caplog.messages if "jusoor_audit " in line]
    assert len(audit_lines) == 1
    payload = json.loads(audit_lines[0].split("jusoor_audit ", 1)[1])
    assert payload["event"] == "task_completed"
    assert payload["status"] == "simulated"
    assert payload["writes_performed"] is False
