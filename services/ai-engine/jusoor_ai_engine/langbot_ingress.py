"""Authenticated LangBot HTTP Bot ingress boundary.

This module verifies the exact raw request bytes before parsing. It only admits
events into an injected durable, atomic accept-once sink; it does not run agents,
perform business actions, or send callbacks.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .identity_lifecycle import HmacActorHasher
from .langbot_http_bot import HttpBotInbound, verify_langbot_signature
from .channel_linking import ChannelLinkService
from .channel_sessions import HmacUpstreamSessionHasher

_MAX_BODY = 1024 * 1024
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9._:-]{8,200}$")
_BOT_REF = re.compile(r"^[A-Za-z0-9._:-]{3,120}$")
_LINK_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{32}$")


class LangBotTrustedContext(BaseModel):
    """Authenticated adapter context; actor_ref is intentionally never persisted."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    platform: str = "http_bot"
    bot_ref: str = Field(min_length=3, max_length=120)
    actor_ref: str = Field(min_length=3, max_length=100)
    actor_ref_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class LangBotQueuedEvent(BaseModel):
    """Privacy-minimized event contract passed to the durable queue."""
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    event_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    platform: str = "http_bot"
    bot_ref: str = Field(min_length=3, max_length=120)
    actor_ref_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_id_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    session_type: str
    message_text: str = Field(min_length=1, max_length=1000)


class DurableInboundEventSink(Protocol):
    async def accept_once(self, event_id: str, event: LangBotQueuedEvent) -> bool:
        """Atomically persist event + unique event_id; False means duplicate.

        Implementations must use a durable shared store and one transaction for
        idempotency reservation and queue insertion. Never use process memory.
        """
        ...


SecretResolver = Callable[[str], str | None]


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON property")
        result[key] = value
    return result


async def _read_limited_body(request: Request) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > _MAX_BODY:
            raise HTTPException(status_code=413, detail="payload_too_large")
        chunks.append(chunk)
    return b"".join(chunks)


def create_langbot_ingress_router(
    *,
    allowed_bot_refs: frozenset[str],
    secret_resolver: SecretResolver,
    actor_hasher: HmacActorHasher,
    event_sink: DurableInboundEventSink,
    session_hasher: HmacUpstreamSessionHasher,
    channel_link_service: ChannelLinkService | None = None,
) -> APIRouter:
    """Create an unmounted router; all secrets and durable infrastructure are injected."""
    if not allowed_bot_refs or any(not _BOT_REF.fullmatch(x) for x in allowed_bot_refs):
        raise ValueError("a non-empty, validated bot allowlist is required")

    router = APIRouter(prefix="/internal/langbot", tags=["internal-langbot"])

    @router.post("/bots/{bot_ref}", status_code=status.HTTP_202_ACCEPTED)
    async def receive_http_bot(bot_ref: str, request: Request) -> Response:
        if not _BOT_REF.fullmatch(bot_ref) or bot_ref not in allowed_bot_refs:
            raise HTTPException(status_code=404, detail="bot_not_found")

        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise HTTPException(status_code=415, detail="application_json_required")

        timestamp = request.headers.get("x-lb-timestamp", "")
        signature = request.headers.get("x-lb-signature", "")
        idempotency_key = request.headers.get("x-lb-idempotency-key", "")
        if idempotency_key and not _IDEMPOTENCY_KEY.fullmatch(idempotency_key):
            raise HTTPException(status_code=400, detail="invalid_idempotency_key")

        secret = secret_resolver(bot_ref)
        if not isinstance(secret, str) or len(secret.encode("utf-8")) < 32:
            raise HTTPException(status_code=503, detail="bot_authentication_unavailable")

        raw_body = await _read_limited_body(request)
        if not verify_langbot_signature(raw_body, timestamp, signature, secret):
            raise HTTPException(status_code=401, detail="invalid_bot_signature")

        try:
            parsed = json.loads(
                raw_body.decode("utf-8"),
                object_pairs_hook=_reject_duplicate_json_keys,
            )
            if not isinstance(parsed, dict):
                raise ValueError("top-level JSON object required")
            inbound = HttpBotInbound.model_validate(parsed)
            if inbound.sender is None or inbound.sender.id is None:
                raise ValueError("authenticated sender ID required")
            message_text = "\n".join(part.text for part in inbound.message)
            if not message_text or len(message_text) > 1000:
                raise ValueError("message length invalid")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, ValidationError):
            raise HTTPException(status_code=400, detail="invalid_inbound_payload") from None

        actor_ref = inbound.sender.id
        try:
            actor_hash = actor_hasher.digest("http_bot", bot_ref, actor_ref)
        except Exception:
            raise HTTPException(status_code=503, detail="identity_hashing_unavailable") from None

        # The raw actor reference exists only for this request and is not queued.
        trusted_context = LangBotTrustedContext(
            bot_ref=bot_ref, actor_ref=actor_ref, actor_ref_hash=actor_hash
        )
        request.state.langbot_trusted_context = trusted_context

        # Consume one-time link challenges before queue persistence so the
        # bearer-like code is never retained as ordinary chat text. Context comes
        # exclusively from the signed webhook payload and trusted bot route.
        if len(inbound.message) == 1:
            candidate = inbound.message[0].text.strip()
            if _LINK_CHALLENGE.fullmatch(candidate):
                if channel_link_service is None:
                    raise HTTPException(
                        status_code=503, detail="channel_link_processing_unavailable"
                    )
                try:
                    channel_link_service.complete_from_trusted_webhook(
                        candidate,
                        platform="http_bot",
                        bot_ref=bot_ref,
                        raw_actor_ref=actor_ref,
                        private_chat=(inbound.session_type == "person"),
                    )
                except Exception:
                    raise HTTPException(
                        status_code=503, detail="channel_link_processing_unavailable"
                    ) from None
                return Response(status_code=status.HTTP_202_ACCEPTED)

        # The optional idempotency header is not part of the upstream HMAC input.
        # Derive replay identity only from authenticated material.
        event_id = hashlib.sha256(
            b"jusoor-langbot-v1\0" + bot_ref.encode() + b"\0"
            + timestamp.encode("ascii") + b"." + raw_body
        ).hexdigest()
        try:
            session_id_hash = session_hasher.digest(
                "http_bot", bot_ref, inbound.session_id
            )
        except Exception:
            raise HTTPException(
                status_code=503, detail="session_hashing_unavailable"
            ) from None
        event = LangBotQueuedEvent(
            event_id=event_id,
            bot_ref=bot_ref,
            actor_ref_hash=actor_hash,
            session_id_hash=session_id_hash,
            session_type=inbound.session_type,
            message_text=message_text,
        )
        try:
            await event_sink.accept_once(event_id, event)
        except Exception:
            # Sink must make retries safe even if its commit result was ambiguous.
            raise HTTPException(status_code=503, detail="event_admission_unavailable") from None

        # Do not reveal whether this was a new event or a replay.
        return Response(status_code=status.HTTP_202_ACCEPTED)

    return router
