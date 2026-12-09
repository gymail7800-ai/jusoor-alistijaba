import hashlib
import hmac
import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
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


def make_client(*, sink=None, secret_resolver=None):
    app = FastAPI()
    sink = sink or Sink()
    app.include_router(create_langbot_ingress_router(
        allowed_bot_refs=frozenset({BOT}),
        secret_resolver=secret_resolver or (lambda ref: SECRET if ref == BOT else None),
        actor_hasher=HmacActorHasher(b"actor-hash-secret-material-32-bytes!"),
        event_sink=sink,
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
