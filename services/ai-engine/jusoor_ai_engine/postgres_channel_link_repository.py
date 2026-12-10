"""Transactional PostgreSQL adapter for one-time channel linking challenges."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import uuid4

from .channel_linking import ChannelLinkRepository, LinkChallenge, LinkCompletion


class PostgresChannelLinkRepository(ChannelLinkRepository):
    """Requires a dedicated server connection using SET ROLE jusoor_identity_writer."""

    def __init__(self, connection_factory: Callable[[], Any]) -> None:
        if not callable(connection_factory):
            raise TypeError("connection_factory must be callable")
        self._connection_factory = connection_factory

    def create_challenge(self, challenge: LinkChallenge) -> None:
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO public.channel_link_challenges
                       (challenge_hash, organization_id, user_id, platform, bot_ref, expires_at)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (challenge.challenge_hash, challenge.organization_ref,
                     challenge.subject_ref, challenge.platform, challenge.bot_ref,
                     challenge.expires_at),
                )

    def consume_and_create_binding(
        self, *, challenge_hash: str, platform: str, bot_ref: str,
        actor_ref_hash: str, private_chat: bool, now: datetime,
        max_attempts: int,
    ) -> LinkCompletion:
        if not private_chat:
            return LinkCompletion("invalid")
        with self._connection_factory() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT organization_id, user_id, platform, bot_ref,
                              expires_at, attempts, consumed_at
                       FROM public.channel_link_challenges
                       WHERE challenge_hash = %s FOR UPDATE""",
                    (challenge_hash,),
                )
                row = cur.fetchone()
                if row is None:
                    return LinkCompletion("invalid")
                org_id, user_id, expected_platform, expected_bot, expires_at, attempts, consumed_at = row
                if consumed_at is not None:
                    return LinkCompletion("replayed")
                if attempts >= max_attempts:
                    return LinkCompletion("exhausted")
                if expires_at <= now:
                    cur.execute(
                        """UPDATE public.channel_link_challenges
                           SET attempts = attempts + 1
                           WHERE challenge_hash = %s""",
                        (challenge_hash,),
                    )
                    return LinkCompletion("expired")
                if expected_platform != platform or expected_bot != bot_ref:
                    cur.execute(
                        """UPDATE public.channel_link_challenges
                           SET attempts = attempts + 1
                           WHERE challenge_hash = %s""",
                        (challenge_hash,),
                    )
                    return LinkCompletion("scope_mismatch")
                # Conditional consume is protected by the row lock and unique hash.
                cur.execute(
                    """UPDATE public.channel_link_challenges
                       SET consumed_at = %s, attempts = attempts + 1
                       WHERE challenge_hash = %s AND consumed_at IS NULL""",
                    (now, challenge_hash),
                )
                if cur.rowcount != 1:
                    return LinkCompletion("replayed")
                binding_id = str(uuid4())
                cur.execute(
                    """INSERT INTO public.channel_bindings
                       (id, organization_id, user_id, platform, bot_ref,
                        actor_ref_hash, status, activated_at, activated_by)
                       VALUES (%s, %s, %s, %s, %s, %s, 'active', %s, %s)""",
                    (binding_id, org_id, user_id, platform, bot_ref,
                     actor_ref_hash, now, user_id),
                )
                cur.execute(
                    """INSERT INTO public.identity_lifecycle_audit
                       (event_ref, action, organization_id, actor_user_id,
                        target_user_id, resource_ref, occurred_at, reason_code)
                       VALUES (%s, 'channel_binding_activated', %s, %s, %s, %s, %s, 'user_request')""",
                    ("evt-" + uuid4().hex, org_id, user_id, user_id, binding_id, now),
                )
                return LinkCompletion("linked", binding_id)
