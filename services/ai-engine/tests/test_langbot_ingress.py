import hashlib
import hmac
import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
from jusoor_ai_engine.channel_sessions import HmacUpstreamSessionHasher
from jusoor_ai_engine.langbot_ingress import (
    LangBotQueuedEvent,
    create_langbot_ingress_router,
)


SECRET = "langbot-inbound-test-secret-" + "x" * 32
BOT = "bot-main-001"


class Sink:
    def __init__(self):
        self.events = {}

    async def accept_once(self, event_id, event):
        if event_id in self.events:
            return False
        self.events[event_id] = event
        return True


def signed_headers(body, *, key="delivery-000001", timestamp=None):
    timestamp = timestamp or str(int(time.time()))
    signature = hmac.new(
        SECRET.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-LB-Timestamp": timestamp,
        "X-LB-Signature": "sha256=" + signature,
        "X-LB-Idempotency-Key": key,
    }


def body_bytes(**updates):
    value = {
        "session_id": "jusoor-session-001",
        "session_type": "person",
        "sender": {"id": "telegram-actor-001", "name": "Synthetic"},
        "message": [{"type": "Plain", "text": "رسالة اختبار آمنة"}],
    }
    value.update(updates)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def make_client(*, sink=None, secret_resolver=None, channel_link_service=None):
    app = FastAPI()
    sink = sink or Sink()
    app.include_router(create_langbot_ingress_router(
        allowed_bot_refs=frozenset({BOT}),
        secret_resolver=secret_resolver or (lambda ref: SECRET if ref == BOT else None),
        actor_hasher=HmacActorHasher(b"actor-hash-secret-material-32-bytes!"),
        session_hasher=HmacUpstreamSessionHasher(b"session-hash-secret-material-32-bytes!"),
        event_sink=sink,
        channel_link_service=channel_link_service,
    ))
    return TestClient(app), sink


def test_valid_signed_event_is_accepted_and_actor_is_hashed():
    client, sink = make_client()
    body = body_bytes()
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body),
    )
    assert response.status_code == 202
    assert len(sink.events) == 1
    event = next(iter(sink.events.values()))
    assert isinstance(event, LangBotQueuedEvent)
    assert event.platform == "http_bot"
    assert event.actor_ref_hash != "telegram-actor-001"
    assert len(event.actor_ref_hash) == 64
    assert len(event.session_id_hash) == 64
    assert event.session_id_hash != "jusoor-session-001"
    assert "jusoor-session-001" not in event.model_dump_json()
    assert "telegram-actor-001" not in event.model_dump_json()
    assert event.message_text == "رسالة اختبار آمنة"


def test_same_idempotency_key_is_not_queued_twice():
    client, sink = make_client()
    body = body_bytes()
    headers = signed_headers(body)
    first = client.post(f"/internal/langbot/bots/{BOT}", content=body, headers=headers)
    second = client.post(f"/internal/langbot/bots/{BOT}", content=body, headers=headers)
    assert first.status_code == second.status_code == 202
    assert len(sink.events) == 1


def test_modified_body_signature_and_stale_timestamp_are_rejected():
    client, sink = make_client()
    body = body_bytes()
    headers = signed_headers(body)
    assert client.post(
        f"/internal/langbot/bots/{BOT}", content=body + b" ",
        headers=headers,
    ).status_code == 401
    stale = signed_headers(body, timestamp="1700000000")
    assert client.post(
        f"/internal/langbot/bots/{BOT}", content=body, headers=stale,
    ).status_code == 401  # TestClient uses real current time, outside the test timestamp window.
    assert len(sink.events) == 0


def test_unknown_bot_and_malformed_idempotency_key_fail_closed():
    client, sink = make_client()
    body = body_bytes()
    headers = signed_headers(body)
    assert client.post(
        "/internal/langbot/bots/unknown-bot", content=body, headers=headers,
    ).status_code == 404
    headers["X-LB-Idempotency-Key"] = "bad key"
    assert client.post(
        f"/internal/langbot/bots/{BOT}", content=body, headers=headers,
    ).status_code == 400
    assert len(sink.events) == 0


def test_missing_sender_identity_is_rejected():
    client, sink = make_client()
    body = body_bytes(sender=None)
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body),
    )
    assert response.status_code == 400
    assert len(sink.events) == 0


def test_duplicate_json_keys_and_extra_identity_fields_are_rejected():
    client, sink = make_client()
    body = b'{"session_id":"one","session_id":"two","sender":{"id":"actor-123"},"message":[{"type":"Plain","text":"hi"}]}'
    assert client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body),
    ).status_code == 400
    body = body_bytes(role="system_admin", organization_id="org-secret")
    assert client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body, key="delivery-000002"),
    ).status_code == 400
    assert len(sink.events) == 0


def test_sink_failure_returns_unavailable_without_claiming_success():
    class BrokenSink:
        async def accept_once(self, event_id, event):
            raise RuntimeError("database details must not leak")

    client, _ = make_client(sink=BrokenSink())
    body = body_bytes()
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body),
    )
    assert response.status_code == 503
    assert "database details" not in response.text


def test_invalid_secret_configuration_is_not_accepted():
    client, _ = make_client(secret_resolver=lambda ref: "short")
    body = body_bytes()
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body),
    )
    assert response.status_code == 503



class FakeChannelLinkService:
    def __init__(self):
        self.calls = []

    def complete_from_trusted_webhook(
        self, token, *, platform, bot_ref, raw_actor_ref, private_chat
    ):
        self.calls.append({
            "token": token, "platform": platform, "bot_ref": bot_ref,
            "raw_actor_ref": raw_actor_ref, "private_chat": private_chat,
        })
        return type("Result", (), {"status": "linked"})()


def test_link_challenge_is_consumed_at_trusted_private_ingress_not_queued():
    link_service = FakeChannelLinkService()
    client, sink = make_client(channel_link_service=link_service)
    challenge = "A" * 32
    body = body_bytes(message=[{"type": "Plain", "text": challenge}])
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body, key="link-delivery-001"),
    )
    assert response.status_code == 202
    assert len(link_service.calls) == 1
    assert link_service.calls[0]["token"] == challenge
    assert link_service.calls[0]["platform"] == "http_bot"
    assert link_service.calls[0]["bot_ref"] == BOT
    assert link_service.calls[0]["raw_actor_ref"] == "telegram-actor-001"
    assert link_service.calls[0]["private_chat"] is True
    assert sink.events == {}


def test_group_chat_challenge_is_not_queued_or_treated_as_private():
    link_service = FakeChannelLinkService()
    client, sink = make_client(channel_link_service=link_service)
    challenge = "B" * 32
    body = body_bytes(
        session_type="group",
        message=[{"type": "Plain", "text": challenge}],
    )
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body, key="link-delivery-002"),
    )
    assert response.status_code == 202
    assert len(link_service.calls) == 1
    assert link_service.calls[0]["private_chat"] is False
    assert sink.events == {}


def test_non_challenge_messages_continue_to_durable_queue():
    link_service = FakeChannelLinkService()
    client, sink = make_client(channel_link_service=link_service)
    body = body_bytes(message=[{"type": "Plain", "text": "مرحباً، هذه رسالة عادية"}])
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body, key="normal-delivery-001"),
    )
    assert response.status_code == 202
    assert link_service.calls == []
    assert len(sink.events) == 1


def test_challenge_is_not_queued_when_link_handler_is_not_configured():
    client, sink = make_client()
    challenge = "C" * 32
    body = body_bytes(message=[{"type": "Plain", "text": challenge}])
    response = client.post(
        f"/internal/langbot/bots/{BOT}", content=body,
        headers=signed_headers(body, key="link-delivery-003"),
    )
    assert response.status_code == 503
    assert sink.events == {}
