"""Real PostgreSQL tests for the isolated durable channel-session guard."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest

from jusoor_ai_engine.channel_sessions import (
    HmacUpstreamSessionHasher,
    PostgresChannelSessionRepository,
    SessionError,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("JUSOOR_TEST_DSN"),
    reason="requires isolated PostgreSQL CI service",
)

HASH_KEY = b"channel-session-test-key-material-32-bytes"


def connect():
    return psycopg.connect(os.environ["JUSOOR_TEST_DSN"])


def session_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_channel_session")
    return conn


def setup_identity(*, role="field_agent"):
    user = str(uuid4())
    org = str(uuid4())
    binding = str(uuid4())
    actor_hash = uuid4().hex + uuid4().hex
    with connect() as conn:
        conn.execute("INSERT INTO auth.users(id) VALUES (%s)", (user,))
        conn.execute("INSERT INTO public.organizations(id) VALUES (%s)", (org,))
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES (%s, %s, %s, 'active', %s, %s, now())""",
            (org, user, role, user, user),
        )
        conn.execute(
            """INSERT INTO public.channel_bindings
               (id, organization_id, user_id, platform, bot_ref, actor_ref_hash,
                status, activated_at, activated_by)
               VALUES (%s, %s, %s, 'http_bot', 'bot-session-test',
                       %s, 'active', now(), %s)""",
            (binding, org, user, actor_hash, user),
        )
    return user, org, binding, actor_hash


def repository(*, clock=None, absolute=timedelta(hours=2), idle=timedelta(minutes=20)):
    return PostgresChannelSessionRepository(
        session_connection, absolute_ttl=absolute, idle_ttl=idle, clock=clock
    )


def authorize(repo, actor_hash, upstream="upstream-session-a"):
    session_hash = HmacUpstreamSessionHasher(HASH_KEY).digest(
        "http_bot", "bot-session-test", upstream
    )
    return repo.authorize_and_touch(
        platform="http_bot", bot_ref="bot-session-test",
        actor_ref_hash=actor_hash, upstream_session_hash=session_hash,
    )


def test_session_created_and_touched_only_for_active_binding_and_membership():
    user, org, binding, actor_hash = setup_identity()
    first_time = datetime.now(timezone.utc)
    repo = repository(clock=lambda: first_time)
    first = authorize(repo, actor_hash)
    later = first_time + timedelta(minutes=3)
    touched = authorize(repository(clock=lambda: later), actor_hash)

    assert first.session_ref == touched.session_ref
    assert touched.subject_ref == user
    assert touched.organization_ref == org
    assert touched.binding_ref == binding
    assert touched.last_activity_at == later
    assert touched.idle_expires_at == later + timedelta(minutes=20)


def test_idle_expiry_is_terminal_and_session_is_not_reactivated():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    with connect() as conn:
        conn.execute(
            """UPDATE public.channel_sessions
               SET idle_expires_at = now() - interval '1 second'
               WHERE id = %s""",
            (first.session_ref,),
        )
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)
    with connect() as conn:
        state = conn.execute(
            "SELECT status FROM public.channel_sessions WHERE id = %s",
            (first.session_ref,),
        ).fetchone()[0]
    assert state == "expired"


def test_membership_suspension_revokes_session_and_denies_future_events():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (org, user),
        )
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)
    with connect() as conn:
        state = conn.execute(
            "SELECT status FROM public.channel_sessions WHERE id = %s",
            (first.session_ref,),
        ).fetchone()[0]
    assert state == "revoked"


def test_revoked_binding_revokes_session_and_denies_future_events():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    with connect() as conn:
        conn.execute(
            "UPDATE public.channel_bindings SET status='revoked', revoked_at=now() WHERE id=%s",
            (binding,),
        )
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)
    with connect() as conn:
        state = conn.execute(
            "SELECT status FROM public.channel_sessions WHERE id = %s",
            (first.session_ref,),
        ).fetchone()[0]
    assert state == "revoked"


def test_owner_can_revoke_session_and_revoked_session_cannot_be_reopened():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    result = repository().revoke(
        session_ref=first.session_ref, requester_ref=user, organization_ref=org
    )
    assert result.status == "revoked"
    with connect() as conn:
        audit = conn.execute(
            """SELECT action, actor_user_id, target_user_id, reason_code
               FROM public.identity_lifecycle_audit WHERE resource_ref = %s""",
            (first.session_ref,),
        ).fetchone()
    assert audit[0] == "channel_session_revoked"
    assert str(audit[1]) == user and str(audit[2]) == user
    assert audit[3] == "user_request"
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)


def test_cross_member_cannot_revoke_another_users_session():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    other, _, _, _ = setup_identity()
    with pytest.raises(SessionError):
        repository().revoke(
            session_ref=first.session_ref, requester_ref=other, organization_ref=org
        )


def test_absolute_expiry_is_terminal():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    with connect() as conn:
        conn.execute(
            """UPDATE public.channel_sessions
               SET expires_at = now() - interval '1 second',
                   idle_expires_at = now() - interval '1 second'
               WHERE id = %s""",
            (first.session_ref,),
        )
    with pytest.raises(SessionError):
        authorize(repository(), actor_hash)
    with connect() as conn:
        state = conn.execute(
            "SELECT status FROM public.channel_sessions WHERE id = %s",
            (first.session_ref,),
        ).fetchone()[0]
    assert state == "expired"


def test_system_admin_can_revoke_member_session_with_audit():
    user, org, binding, actor_hash = setup_identity()
    first = authorize(repository(), actor_hash)
    admin = str(uuid4())
    with connect() as conn:
        conn.execute("INSERT INTO auth.users(id) VALUES (%s)", (admin,))
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES (%s, %s, 'system_admin', 'active', %s, %s, now())""",
            (org, admin, admin, admin),
        )
    result = repository().revoke(
        session_ref=first.session_ref, requester_ref=admin, organization_ref=org
    )
    assert result.status == "revoked"
    with connect() as conn:
        audit = conn.execute(
            """SELECT actor_user_id, target_user_id, reason_code
               FROM public.identity_lifecycle_audit WHERE resource_ref = %s""",
            (first.session_ref,),
        ).fetchone()
    assert str(audit[0]) == admin and str(audit[1]) == user
    assert audit[2] == "administrative_cleanup"
