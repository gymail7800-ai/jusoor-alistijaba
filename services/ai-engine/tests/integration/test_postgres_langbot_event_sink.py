import asyncio
import os
import uuid

import psycopg
import pytest

from jusoor_ai_engine.langbot_ingress import LangBotQueuedEvent
from jusoor_ai_engine.postgres_langbot_event_sink import PostgresLangBotEventSink


@pytest.fixture
def dsn():
    value = os.environ.get("JUSOOR_TEST_DSN")
    if not value:
        pytest.skip("JUSOOR_TEST_DSN is not configured")
    return value


def test_postgres_sink_inserts_once_and_preserves_only_hashed_actor(dsn):
    event_id = uuid.uuid4().hex + uuid.uuid4().hex
    event = LangBotQueuedEvent(
        event_id=event_id,
        bot_ref="bot-main-001",
        actor_ref_hash="a" * 64,
        session_id_hash="b" * 64,
        session_type="person",
        message_text="Synthetic inbound test",
    )
    sink = PostgresLangBotEventSink(lambda: psycopg.connect(dsn))

    assert asyncio.run(sink.accept_once(event_id, event)) is True
    assert asyncio.run(sink.accept_once(event_id, event)) is False

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """SELECT event_id, platform, actor_ref_hash, session_id_hash, message_text, status
               FROM public.langbot_inbound_events WHERE event_id = %s""",
            (event_id,),
        ).fetchone()
    assert row == (event_id, "http_bot", "a" * 64, "b" * 64, "Synthetic inbound test", "queued")


def test_sink_rejects_event_identity_mismatch(dsn):
    event = LangBotQueuedEvent(
        event_id="b" * 64,
        bot_ref="bot-main-001",
        actor_ref_hash="c" * 64,
        session_id_hash="c" * 64,
        session_type="person",
        message_text="Synthetic mismatch test",
    )
    sink = PostgresLangBotEventSink(lambda: psycopg.connect(dsn))
    with pytest.raises(ValueError, match="event identity mismatch"):
        asyncio.run(sink.accept_once("d" * 64, event))
