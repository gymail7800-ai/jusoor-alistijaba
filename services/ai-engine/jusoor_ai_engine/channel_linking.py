"""Single-use account-to-channel linking primitives; no routes or secret loading.

The repository adapter must atomically consume a challenge, create a binding,
and append metadata-only audit. Plaintext challenge values are returned once
and are never passed to persistence.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal, Protocol

from .identity_lifecycle import HmacActorHasher
from dataclasses import dataclass

Platform = Literal["telegram", "http_bot"]
ChallengeStatus = Literal["linked", "invalid", "expired", "exhausted", "replayed", "scope_mismatch"]


@dataclass(frozen=True)
class VerifiedLinkAccount:
    """Account identity derived from a verified JWT and active server membership."""
    subject_ref: str
    organization_ref: str
    role: str
    membership_active: bool = True


@dataclass(frozen=True)
class LinkChallenge:
    challenge_hash: str
    organization_ref: str
    subject_ref: str
    platform: Platform
    bot_ref: str
    expires_at: datetime


@dataclass(frozen=True)
class LinkCompletion:
    status: ChallengeStatus
    binding_ref: str | None = None


class ChannelLinkRepository(Protocol):
    def create_challenge(self, challenge: LinkChallenge) -> None: ...
    def consume_and_create_binding(
        self, *, challenge_hash: str, platform: str, bot_ref: str,
        actor_ref_hash: str, private_chat: bool, now: datetime,
        max_attempts: int,
    ) -> LinkCompletion: ...


class ChannelLinkService:
    """Issue short-lived challenges and consume them from trusted webhook context."""

    def __init__(
        self,
        repository: ChannelLinkRepository,
        actor_hasher: HmacActorHasher,
        challenge_pepper: bytes,
        *,
        clock=lambda: datetime.now(timezone.utc),
    ) -> None:
        if not isinstance(challenge_pepper, bytes) or len(challenge_pepper) < 32:
            raise ValueError("challenge pepper must contain at least 32 bytes")
        self._repository = repository
        self._actor_hasher = actor_hasher
        self._pepper = challenge_pepper
        self._clock = clock

    def issue(
        self, identity: VerifiedLinkAccount, *, platform: Platform, bot_ref: str
    ) -> str:
        if not isinstance(identity, VerifiedLinkAccount) or identity.membership_active is not True:
            raise ValueError("verified active account membership required")
        if platform not in {"telegram", "http_bot"}:
            raise ValueError("unsupported linking platform")
        if not isinstance(bot_ref, str) or not 3 <= len(bot_ref) <= 120:
            raise ValueError("invalid bot reference")
        now = self._now()
        # 192 bits from the CSPRNG; base32 is chat-friendly and case-insensitive.
        token = secrets.token_urlsafe(24)
        digest = self._challenge_digest(token)
        self._repository.create_challenge(LinkChallenge(
            challenge_hash=digest,
            organization_ref=identity.organization_ref,
            subject_ref=identity.subject_ref,
            platform=platform,
            bot_ref=bot_ref,
            expires_at=now + timedelta(minutes=5),
        ))
        return token

    def complete_from_trusted_webhook(
        self, token: str, *, platform: Platform, bot_ref: str,
        raw_actor_ref: str, private_chat: bool,
    ) -> LinkCompletion:
        # These values must be supplied only by the authenticated LangBot adapter.
        if (
            not isinstance(token, str) or not 20 <= len(token) <= 100
            or not isinstance(raw_actor_ref, str) or not 1 <= len(raw_actor_ref) <= 256
            or not isinstance(bot_ref, str) or not 3 <= len(bot_ref) <= 120
            or platform not in {"telegram", "http_bot"}
            or type(private_chat) is not bool
        ):
            return LinkCompletion("invalid")
        actor_hash = self._actor_hasher.digest(platform, bot_ref, raw_actor_ref)
        return self._repository.consume_and_create_binding(
            challenge_hash=self._challenge_digest(token),
            platform=platform,
            bot_ref=bot_ref,
            actor_ref_hash=actor_hash,
            private_chat=private_chat,
            now=self._now(),
            max_attempts=5,
        )

    def _challenge_digest(self, token: str) -> str:
        return hmac.new(
            self._pepper, b"jusoor-channel-link-v1:" + token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("clock must return timezone-aware datetime")
        return value.astimezone(timezone.utc)
