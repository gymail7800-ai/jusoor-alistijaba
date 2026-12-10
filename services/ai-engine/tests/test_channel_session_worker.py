import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from jusoor_ai_engine.postgres_langbot_queue_worker import LangBotQueueWorker


EVENT = SimpleNamespace(
    event_id="e" * 64, platform="http_bot", bot_ref="bot-main",
    actor_ref_hash="a" * 64, session_id_hash="b" * 64,
    session_type="person", message_text="synthetic", attempts=1,
    lease_owner="lease",
)


class QueueRepository:
    def __init__(self):
        self.retries = []
        self.acks = []
    def claim_one(self, *args, **kwargs):
        return EVENT
    def retry(self, event_id, lease_owner, code):
        self.retries.append((event_id, lease_owner, code))
        return True
    def acknowledge(self, event_id, lease_owner):
        self.acks.append((event_id, lease_owner))
        return True


class SessionGuard:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []
    def authorize_and_touch(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise ValueError("private failure")
        return SimpleNamespace(session_ref="00000000-0000-4000-8000-000000000001")


def test_agent_facing_handler_fails_closed_without_session_guard():
    repo = QueueRepository()
    worker = LangBotQueueWorker(repo)
    called = []
    async def handler(_event, _session):
        called.append(True)

    result = asyncio.run(worker.process_one_authorized(handler))
    assert result == "session_guard_unavailable"
    assert called == []
    assert repo.retries[0][2] == "authorization_denied"


def test_agent_facing_handler_runs_only_after_session_authorization():
    repo = QueueRepository()
    guard = SessionGuard()
    worker = LangBotQueueWorker(repo, session_guard=guard)
    called = []
    async def handler(event, session):
        called.append((event.event_id, session.session_ref))

    result = asyncio.run(worker.process_one_authorized(handler))
    assert result == "processed"
    assert len(guard.calls) == 1
    assert guard.calls[0]["actor_ref_hash"] == EVENT.actor_ref_hash
    assert guard.calls[0]["upstream_session_hash"] == EVENT.session_id_hash
    assert called == [(EVENT.event_id, "00000000-0000-4000-8000-000000000001")]
    assert len(repo.acks) == 1


def test_agent_facing_handler_never_runs_when_session_is_revoked_or_expired():
    repo = QueueRepository()
    guard = SessionGuard(fail=True)
    worker = LangBotQueueWorker(
        repo, session_guard=guard,
    )
    called = []
    async def handler(_event, _session):
        called.append(True)

    result = asyncio.run(worker.process_one_authorized(handler))
    assert result == "authorization_denied"
    assert called == []
    assert repo.retries[0][2] == "authorization_denied"
    assert repo.acks == []


def test_agent_facing_handler_rejects_group_chat_even_with_a_session_guard():
    repo = QueueRepository()
    guard = SessionGuard()
    group_event = SimpleNamespace(**{
        **EVENT.__dict__, "session_type": "group"
    })
    repo.claim_one = lambda *args, **kwargs: group_event
    worker = LangBotQueueWorker(repo, session_guard=guard)
    called = []
    async def handler(_event, _session):
        called.append(True)

    result = asyncio.run(worker.process_one_authorized(handler))
    assert result == "private_chat_required"
    assert guard.calls == []
    assert called == []
    assert repo.retries[0][2] == "authorization_denied"
