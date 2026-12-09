"""Synthetic-only session lifecycle model for LangBot HTTP Bot sync/reset.

This is an in-memory test harness, not a LangBot runtime or production session store.
The tenant scope is supplied by a trusted caller; it is never read from inbound JSON.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .langbot_http_bot import HttpBotInbound, simulate_http_bot_payload

_REF = r"^[A-Za-z0-9._:-]+$"


class MockSessionResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    session_id: str = Field(min_length=3, max_length=100, pattern=_REF)
    session_type: Literal["person", "group"] = "person"


class MockSessionTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    event_id: str = Field(min_length=8, max_length=100, pattern=_REF)
    response_draft: str = Field(min_length=1, max_length=1800)


class MockSessionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    scope_ref: str = Field(min_length=3, max_length=100, pattern=_REF)
    session_id: str = Field(min_length=3, max_length=100, pattern=_REF)
    session_type: Literal["person", "group"]
    turns: tuple[MockSessionTurn, ...] = ()
    simulation_only: Literal[True] = True
    persistence_performed: Literal[False] = False


class MockSessionRegistry:
    """Bounded in-memory registry keyed by trusted scope + type + session ID."""

    def __init__(self, *, max_sessions: int = 512, max_turns_per_session: int = 20):
        if max_sessions < 1 or max_turns_per_session < 1:
            raise ValueError("registry limits must be positive")
        self.max_sessions = max_sessions
        self.max_turns_per_session = max_turns_per_session
        self._sessions: dict[tuple[str, str, str], list[MockSessionTurn]] = {}

    @staticmethod
    def _trusted_scope(scope_ref: str) -> str:
        if not isinstance(scope_ref, str) or not re.fullmatch(_REF, scope_ref):
            raise ValueError("a valid trusted scope_ref is required")
        if len(scope_ref) < 3 or len(scope_ref) > 100:
            raise ValueError("trusted scope_ref length is invalid")
        return scope_ref

    @staticmethod
    def _key(scope_ref: str, session_id: str, session_type: str) -> tuple[str, str, str]:
        scope = MockSessionRegistry._trusted_scope(scope_ref)
        request = MockSessionResetRequest(
            session_id=session_id, session_type=session_type
        )
        return (scope, request.session_type, request.session_id)

    def sync(
        self, *, trusted_scope_ref: str, payload: dict, event_id: str
    ) -> MockSessionSnapshot:
        """Simulate one sync turn and return only its trusted scoped session state."""
        inbound = HttpBotInbound.model_validate(payload)
        key = self._key(trusted_scope_ref, inbound.session_id, inbound.session_type)
        if key not in self._sessions and len(self._sessions) >= self.max_sessions:
            raise RuntimeError("synthetic session registry capacity reached")

        result = simulate_http_bot_payload(payload, event_id=event_id)
        turn = MockSessionTurn(event_id=event_id, response_draft=result.response_draft)
        turns = self._sessions.setdefault(key, [])
        turns.append(turn)
        del turns[:-self.max_turns_per_session]
        return self.snapshot(
            trusted_scope_ref=trusted_scope_ref,
            session_id=inbound.session_id,
            session_type=inbound.session_type,
        )

    def snapshot(
        self, *, trusted_scope_ref: str, session_id: str, session_type: str = "person"
    ) -> MockSessionSnapshot:
        key = self._key(trusted_scope_ref, session_id, session_type)
        turns = tuple(self._sessions.get(key, ()))
        return MockSessionSnapshot(
            scope_ref=key[0],
            session_type=key[1],
            session_id=key[2],
            turns=turns,
        )

    def reset(self, *, trusted_scope_ref: str, payload: dict) -> bool:
        """Remove only the exact synthetic session selected by trusted scope."""
        request = MockSessionResetRequest.model_validate(payload)
        key = self._key(trusted_scope_ref, request.session_id, request.session_type)
        return self._sessions.pop(key, None) is not None

    @property
    def session_count(self) -> int:
        return len(self._sessions)

class MockSyncCollector:
    """Model LangBot's sync reply collection, including cumulative stream snapshots."""

    def __init__(self) -> None:
        self._replies: list[list[dict]] = []
        self._open_streams: dict[str, int] = {}

    @property
    def parts(self) -> tuple[dict, ...]:
        return tuple(part for reply in self._replies for part in reply)

    def add(
        self,
        parts: list[dict],
        *,
        stream_key: str | None = None,
        closes_stream: bool = False,
    ) -> None:
        # Store validated plain message components only in this synthetic model.
        from .langbot_http_bot import PlainReply

        safe_parts = [
            PlainReply.model_validate(part).model_dump() for part in parts
        ]
        if stream_key is None:
            self._replies.append(safe_parts)
            return
        index = self._open_streams.get(stream_key)
        if index is None:
            index = len(self._replies)
            self._replies.append([])
            self._open_streams[stream_key] = index
        self._replies[index] = safe_parts
        if closes_stream:
            self._open_streams.pop(stream_key, None)
