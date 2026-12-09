"""Offline contract for LangBot's documented HTTP Bot transport.

Synthetic fixtures only: no HTTP route, network, persistence, or credential access.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .channel_simulation import ChannelSimulationResult, SyntheticChannelEvent, simulate_channel_event

_ID = r"^[A-Za-z0-9._:-]+$"
_SIG = re.compile(r"^sha256=[0-9a-f]{64}$")
_MAX_BODY = 1024 * 1024


class PlainSegment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    type: Literal["Plain"]
    text: str = Field(min_length=1, max_length=1000)


class Sender(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    id: str | None = Field(default=None, min_length=3, max_length=100, pattern=_ID)
    name: str | None = Field(default=None, max_length=100)


class HttpBotInbound(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    session_id: str = Field(min_length=3, max_length=100, pattern=_ID)
    session_type: Literal["person", "group"] = "person"
    sender: Sender | None = None
    message: list[PlainSegment] = Field(min_length=1, max_length=16)


class PlainReply(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    type: Literal["Plain"] = "Plain"
    text: str = Field(min_length=1, max_length=1800)


class MockCallbackDraft(BaseModel):
    """Callback-shaped draft, explicitly marked as not delivered."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    session_id: str = Field(min_length=3, max_length=100, pattern=_ID)
    reply_to: str = Field(min_length=3, max_length=100, pattern=_ID)
    sequence: Literal[1] = 1
    is_final: Literal[True] = True
    stream: Literal[False] = False
    message: list[PlainReply] = Field(min_length=1, max_length=1)
    simulation_only: Literal[True] = True
    delivery_performed: Literal[False] = False


def verify_langbot_signature(raw_body: bytes, timestamp: str, signature: str,
                              secret: str, *, now: int | None = None) -> bool:
    """Pure verifier for LangBot's documented HMAC-SHA256 signing format."""
    if not isinstance(raw_body, bytes) or len(raw_body) > _MAX_BODY:
        return False
    if not isinstance(secret, str) or len(secret.encode("utf-8")) < 32:
        return False
    if not isinstance(timestamp, str) or not timestamp.isdigit() or len(timestamp) > 12:
        return False
    if not isinstance(signature, str) or not _SIG.fullmatch(signature):
        return False
    current = int(time.time()) if now is None else now
    if abs(current - int(timestamp)) > 300:
        return False
    signed = timestamp.encode("ascii") + b"." + raw_body
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def to_synthetic_event(inbound: HttpBotInbound, *, event_id: str) -> SyntheticChannelEvent:
    text = "\n".join(segment.text for segment in inbound.message)
    if len(text) > 1000:
        raise ValueError("combined message exceeds the synthetic limit")
    return SyntheticChannelEvent(
        synthetic=True, channel="http_bot", event_id=event_id,
        conversation_ref=inbound.session_id,
        actor_ref=(inbound.sender.id if inbound.sender and inbound.sender.id else "langbot-synthetic-actor"),
        message_text=text,
    )


def simulate_http_bot_payload(payload: dict, *, event_id: str) -> ChannelSimulationResult:
    inbound = HttpBotInbound.model_validate(payload)
    return simulate_channel_event(to_synthetic_event(inbound, event_id=event_id))


def build_mock_callback_draft(result: ChannelSimulationResult, *,
                              session_id: str, reply_to: str) -> MockCallbackDraft:
    return MockCallbackDraft(
        session_id=session_id, reply_to=reply_to,
        message=[PlainReply(text=result.response_draft)],
    )
