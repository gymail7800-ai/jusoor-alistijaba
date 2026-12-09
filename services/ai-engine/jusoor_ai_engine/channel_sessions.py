"""Fail-closed durable channel-session guard and PostgreSQL adapter.

The adapter is server-only and must SET ROLE jusoor_channel_session. Every
inbound event rechecks binding and membership state before touching a session.
No agent dispatch, network access, or secret loading is implemented here.
"""
from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


Platform = Literal["telegram", "web", "http_bot"]


class SessionError(ValueError):
    """Safe session failure; contains no raw channel identifiers or secrets."""


class SessionStrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AuthorizedChannelSession(SessionStrictModel):
    session_ref: str = Field(min_length=36, max_length=36)
    organization_ref: str = Field(min_length=3, max_length=120)
    subject_ref: str = Field(min_length=3, max_length=120)
    binding_ref: str = Field(min_length=36, max_length=36)
    platform: Platform
    bot_ref: str = Field(min_length=3, max_length=120)
    created_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    idle_expires_at: datetime


class SessionRevocation(SessionStrictModel):
    session_ref: str
    status: Literal["revoked"]


class HmacUpstreamSessionHasher:
    """Pseudonymize upstream session IDs with a dedicated injected HMAC key."""

    def __init__(self, secret: bytes) -> None:
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ValueError("session hashing key must contain at least 32 bytes")
        self._secret = secret

    def digest(self, platform: str, bot_ref: str, upstream_session_ref: str) -> str:
        if not all(isinstance(value, str) and value.strip() for value in (
            platform, bot_ref, upstream_session_ref
        )):
            raise SessionError("invalid session context")
        canonical = (
            f"jusoor-session-v1:{platform}:{bot_ref}:{upstream_session_ref}"
        ).encode("utf-8")
        return hmac.new(self._secret, canonical, hashlib.sha256).hexdigest()


class PostgresChannelSessionRepository:
    """Transactional session guard; connection must SET ROLE jusoor_channel_session."""

    def __init__(
        self,
        connection_factory: Callable[[], Any],
        *,
        absolute_ttl: timedelta = timedelta(hours=24),
        idle_ttl: timedelta = timedelta(minutes=30),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        if absolute_ttl <= timedelta(0) or idle_ttl <= timedelta(0):
            raise ValueError("session TTL values must be positive")
        if idle_ttl > absolute_ttl:
            raise ValueError("idle TTL cannot exceed absolute TTL")
        self._connection_factory = connection_factory
        self._absolute_ttl = absolute_ttl
        self._idle_ttl = idle_ttl
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def authorize_and_touch(
        self, *, platform: Platform, bot_ref: str, actor_ref_hash: str,
        upstream_session_hash: str,
    ) -> AuthorizedChannelSession:
        for digest in (actor_ref_hash, upstream_session_hash):
            if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise SessionError("invalid channel session context")
        now = self._now()
        denied = False
        result = None
        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT b.id::text, b.organization_id::text, b.user_id::text,
                              b.status, m.status
                       FROM public.channel_bindings AS b
                       JOIN public.organization_memberships AS m
                         ON m.organization_id = b.organization_id
                        AND m.user_id = b.user_id
                       WHERE b.platform = %s AND b.bot_ref = %s
                         AND b.actor_ref_hash = %s
                       FOR UPDATE OF b, m""",
                    (platform, bot_ref, actor_ref_hash),
                )
                binding = cursor.fetchone()
                if binding is None:
                    denied = True
                else:
                    binding_ref, org_ref, user_ref, binding_status, member_status = binding
                    cursor.execute(
                        """SELECT id::text, status, created_at, last_activity_at,
                                  expires_at, idle_expires_at
                           FROM public.channel_sessions
                           WHERE binding_id = %s::uuid
                             AND upstream_session_hash = %s
                           FOR UPDATE""",
                        (binding_ref, upstream_session_hash),
                    )
                    session = cursor.fetchone()
                    if binding_status != "active" or member_status != "active":
                        if session is not None and session[1] == "active":
                            cursor.execute(
                                """UPDATE public.channel_sessions
                                   SET status = 'revoked', revoked_at = %s
                                   WHERE id = %s::uuid AND status = 'active'""",
                                (now, session[0]),
                            )
                        denied = True
                    elif session is None:
                        session_ref = str(uuid4())
                        absolute_expiry = now + self._absolute_ttl
                        idle_expiry = min(now + self._idle_ttl, absolute_expiry)
                        cursor.execute(
                            """INSERT INTO public.channel_sessions
                               (id, organization_id, user_id, binding_id, platform,
                                bot_ref, upstream_session_hash, status, created_at,
                                last_activity_at, expires_at, idle_expires_at)
                               VALUES (%s::uuid, %s::uuid, %s::uuid, %s::uuid,
                                       %s, %s, %s, 'active', %s, %s, %s, %s)""",
                            (session_ref, org_ref, user_ref, binding_ref, platform,
                             bot_ref, upstream_session_hash, now, now,
                             absolute_expiry, idle_expiry),
                        )
                        result = AuthorizedChannelSession(
                            session_ref=session_ref, organization_ref=org_ref,
                            subject_ref=user_ref, binding_ref=binding_ref,
                            platform=platform, bot_ref=bot_ref, created_at=now,
                            last_activity_at=now, expires_at=absolute_expiry,
                            idle_expires_at=idle_expiry,
                        )
                    else:
                        session_ref, session_status, created, last_activity, expires, idle_expires = session
                        if (
                            session_status != "active"
                            or now >= expires
                            or now >= idle_expires
                        ):
                            if session_status == "active":
                                cursor.execute(
                                    """UPDATE public.channel_sessions
                                       SET status = 'expired'
                                       WHERE id = %s::uuid AND status = 'active'""",
                                    (session_ref,),
                                )
                            denied = True
                        else:
                            next_idle = min(now + self._idle_ttl, expires)
                            cursor.execute(
                                """UPDATE public.channel_sessions
                                   SET last_activity_at = %s, idle_expires_at = %s
                                   WHERE id = %s::uuid AND status = 'active'""",
                                (now, next_idle, session_ref),
                            )
                            result = AuthorizedChannelSession(
                                session_ref=session_ref, organization_ref=org_ref,
                                subject_ref=user_ref, binding_ref=binding_ref,
                                platform=platform, bot_ref=bot_ref, created_at=created,
                                last_activity_at=now, expires_at=expires,
                                idle_expires_at=next_idle,
                            )
        if denied or result is None:
            raise SessionError("channel session is not authorized")
        return result

    def revoke(
        self, *, session_ref: str, requester_ref: str, organization_ref: str
    ) -> SessionRevocation:
        now = self._now()
        with self._connection_factory() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT s.id::text, s.user_id::text, s.status,
                              m.role, m.status, s.organization_id::text
                       FROM public.channel_sessions AS s
                       JOIN public.organization_memberships AS m
                         ON m.organization_id = s.organization_id
                        AND m.user_id = %s::uuid
                       WHERE s.id = %s::uuid
                         AND s.organization_id = %s::uuid
                       FOR UPDATE OF s, m""",
                    (requester_ref, session_ref, organization_ref),
                )
                row = cursor.fetchone()
                if row is None:
                    raise SessionError("channel session not found")
                found_ref, owner_ref, state, role, membership_status, found_org = row
                if membership_status != "active":
                    raise SessionError("active membership required")
                if owner_ref != requester_ref and role != "system_admin":
                    raise SessionError("channel session not found")
                if state != "active":
                    raise SessionError("channel session is not active")
                cursor.execute(
                    """UPDATE public.channel_sessions
                       SET status = 'revoked', revoked_at = %s
                       WHERE id = %s::uuid AND status = 'active'""",
                    (now, found_ref),
                )
                if cursor.rowcount != 1:
                    raise SessionError("channel session transition conflict")
                cursor.execute(
                    """INSERT INTO public.identity_lifecycle_audit
                       (event_ref, action, organization_id, actor_user_id,
                        target_user_id, resource_ref, occurred_at, reason_code)
                       VALUES (%s, 'channel_session_revoked', %s::uuid,
                               %s::uuid, %s::uuid, %s, %s, %s)""",
                    (
                        f"session-revoke-{uuid4().hex}", found_org,
                        requester_ref, owner_ref, found_ref, now,
                        "user_request" if owner_ref == requester_ref
                        else "administrative_cleanup",
                    ),
                )
        return SessionRevocation(session_ref=str(found_ref), status="revoked")

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise SessionError("clock must return timezone-aware datetime")
        return value

