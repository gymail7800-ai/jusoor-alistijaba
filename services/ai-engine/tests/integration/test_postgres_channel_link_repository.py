from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
from uuid import UUID

import psycopg
import pytest

from jusoor_ai_engine.channel_linking import LinkChallenge
from jusoor_ai_engine.postgres_channel_link_repository import PostgresChannelLinkRepository

DSN = os.environ.get("JUSOOR_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="ephemeral PostgreSQL DSN not configured")
ORG = "10000000-0000-4000-8000-000000000001"
USER = "00000000-0000-4000-8000-000000000001"


@contextmanager
def writer_connection():
    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute("SET ROLE jusoor_identity_writer")
        yield conn


def test_postgres_challenge_consumption_creates_binding_and_audit_atomically():
    repo = PostgresChannelLinkRepository(writer_connection)
    challenge_hash = "c" * 64
    now = datetime.now(timezone.utc)
    repo.create_challenge(LinkChallenge(
        challenge_hash=challenge_hash, organization_ref=ORG, subject_ref=USER,
        platform="telegram", bot_ref="bot-test", expires_at=now + timedelta(minutes=5),
    ))

    result = repo.consume_and_create_binding(
        challenge_hash=challenge_hash, platform="telegram", bot_ref="bot-test",
        actor_ref_hash="a" * 64, private_chat=True, now=now, max_attempts=5,
    )
    assert result.status == "linked"
    UUID(result.binding_ref)

    replay = repo.consume_and_create_binding(
        challenge_hash=challenge_hash, platform="telegram", bot_ref="bot-test",
        actor_ref_hash="a" * 64, private_chat=True, now=now, max_attempts=5,
    )
    assert replay.status == "replayed"

    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, activated_by FROM public.channel_bindings WHERE id=%s",
                        (result.binding_ref,))
            assert cur.fetchone() == ("active", UUID(USER))
            cur.execute("SELECT count(*) FROM public.identity_lifecycle_audit WHERE resource_ref=%s",
                        (result.binding_ref,))
            assert cur.fetchone()[0] == 1
