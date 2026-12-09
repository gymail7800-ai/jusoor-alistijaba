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
