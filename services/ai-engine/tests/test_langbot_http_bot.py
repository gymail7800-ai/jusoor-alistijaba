import hashlib
import hmac

import pytest
from pydantic import ValidationError

from jusoor_ai_engine.langbot_http_bot import (
    HttpBotInbound, InMemoryIdempotencyWindow, build_mock_callback_draft,
    simulate_http_bot_payload, verify_langbot_callback_signature,
    verify_langbot_signature,
)


def payload(**updates):
    value = {
        "session_id": "jusoor-case-1001",
        "session_type": "person",
        "sender": {"id": "synthetic-user-01", "name": "Synthetic User"},
        "message": [{"type": "Plain", "text": "أحتاج معرفة حالة الطلب التجريبي"}],
    }
    value.update(updates)
    return value


def test_inbound_maps_to_mock_engine_only():
    result = simulate_http_bot_payload(payload(), event_id="langbot-event-0001")
    assert result.channel == "http_bot"
    assert result.requires_human_approval is True
    assert result.writes_performed is False
    assert result.external_delivery_performed is False



def test_sender_metadata_is_optional():
    result = simulate_http_bot_payload(
        payload(sender=None), event_id="langbot-event-optional-sender"
    )
    assert result.channel == "http_bot"
    assert result.writes_performed is False

def test_identity_and_role_claims_are_rejected():
    with pytest.raises(ValidationError):
        HttpBotInbound.model_validate(payload(role="admin", organization_id="trusted"))


def test_only_plain_text_segments_are_admitted():
    with pytest.raises(ValidationError):
        HttpBotInbound.model_validate(payload(message=[{"type": "Image", "url": "https://example.test"}]))


def test_combined_message_limit_is_enforced():
    with pytest.raises(ValueError):
        simulate_http_bot_payload(
            payload(message=[{"type": "Plain", "text": "x" * 1000}] * 2),
            event_id="langbot-event-0002",
        )


def test_callback_draft_never_claims_delivery():
    result = simulate_http_bot_payload(payload(), event_id="langbot-event-0003")
    draft = build_mock_callback_draft(result, session_id="jusoor-case-1001", reply_to="inbound-msg-1001")
    assert draft.simulation_only is True
    assert draft.delivery_performed is False
    assert draft.is_final is True


def test_valid_recent_hmac_signature():
    secret, timestamp, body = "s" * 32, "1700000000", b'{"session_id":"test"}'
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    assert verify_langbot_signature(body, timestamp, "sha256=" + digest, secret, now=1700000000)


def test_expired_or_modified_hmac_is_rejected():
    secret, timestamp, body = "s" * 32, "1700000000", b'{"message":"safe"}'
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    sig = "sha256=" + digest
    assert not verify_langbot_signature(body, timestamp, sig, secret, now=1700000400)
    assert not verify_langbot_signature(body + b" ", timestamp, sig, secret, now=1700000000)
    assert not verify_langbot_signature(body, timestamp, sig, "short", now=1700000000)


def test_idempotency_window_rejects_duplicates_and_expires_old_keys():
    window = InMemoryIdempotencyWindow(ttl_seconds=10, max_entries=2)
    assert window.reserve("event-1", now=100) == "accepted"
    assert window.reserve("event-1", now=105) == "duplicate"
    assert window.reserve("event-2", now=106) == "accepted"
    assert window.reserve("event-3", now=107) == "overloaded"
    assert window.reserve("event-1", now=111) == "accepted"


def test_multipart_callback_drafts_preserve_sequence_and_final_marker():
    result = simulate_http_bot_payload(payload(), event_id="langbot-event-multipart")
    parts = [
        build_mock_callback_draft(
            result, session_id="jusoor-case-1001", reply_to="inbound-msg-1001",
            sequence=1, is_final=False,
        ),
        build_mock_callback_draft(
            result, session_id="jusoor-case-1001", reply_to="inbound-msg-1001",
            sequence=2, is_final=False, stream=True,
        ),
        build_mock_callback_draft(
            result, session_id="jusoor-case-1001", reply_to="inbound-msg-1001",
            sequence=3, is_final=True,
        ),
    ]
    assert [part.sequence for part in parts] == [1, 2, 3]
    assert [part.is_final for part in parts] == [False, False, True]
    assert parts[1].stream is True
    assert all(part.simulation_only and not part.delivery_performed for part in parts)
    assert all(part.timestamp.endswith("Z") for part in parts)


def test_outbound_callback_signature_uses_same_hmac_contract():
    secret, timestamp, body = "outbound-secret-" + "x" * 32, "1700000000", b'{"reply":"draft"}'
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    assert verify_langbot_callback_signature(
        body, timestamp, "sha256=" + digest, secret, now=1700000000
    )
    assert not verify_langbot_callback_signature(
        body, timestamp, "sha256=" + digest, "wrong-secret-" + "y" * 32, now=1700000000
    )
