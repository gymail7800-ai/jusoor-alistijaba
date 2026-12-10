import pytest
from pydantic import ValidationError

from jusoor_ai_engine.channel_simulation import (
    SyntheticChannelEvent,
    simulate_channel_event,
)


def sample_event(**overrides):
    values = {
        "synthetic": True,
        "channel": "telegram",
        "event_id": "test-event-0001",
        "conversation_ref": "test-chat-01",
        "actor_ref": "synthetic-user-01",
        "message_text": "أحتاج معرفة حالة الطلب التجريبي",
    }
    values.update(overrides)
    return SyntheticChannelEvent(**values)


def test_synthetic_channel_event_runs_only_mock_path():
    result = simulate_channel_event(sample_event())
    assert result.status == "simulated"
    assert result.event_id == "test-event-0001"
    assert result.channel == "telegram"
    assert result.requires_human_approval is True
    assert result.writes_performed is False
    assert result.external_delivery_performed is False
    assert "مسودة رد تجريبية" in result.response_draft


def test_web_channel_is_supported_in_simulation():
    result = simulate_channel_event(sample_event(channel="web"))
    assert result.channel == "web"
    assert result.writes_performed is False


def test_non_synthetic_event_is_rejected():
    with pytest.raises(ValidationError):
        sample_event(synthetic=False)


def test_identity_and_role_claims_are_not_accepted():
    with pytest.raises(ValidationError):
        sample_event(role="admin", organization_id="trusted")


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        sample_event(send_message=True)


def test_oversized_message_is_rejected():
    with pytest.raises(ValidationError):
        sample_event(message_text="x" * 1001)


def test_event_identifiers_reject_whitespace_and_special_characters():
    with pytest.raises(ValidationError):
        sample_event(event_id="bad event id")
