import pytest
from pydantic import ValidationError

from jusoor_ai_engine.langbot_session_lifecycle import MockSessionRegistry, MockSyncCollector


def payload(session_id="case-session-100", **extra):
    value = {
        "session_id": session_id,
        "session_type": "person",
        "sender": {"id": "synthetic-user-1", "name": "Synthetic"},
        "message": [{"type": "Plain", "text": "استفسار تجريبي عن حالة الطلب"}],
    }
    value.update(extra)
    return value


def test_sync_creates_only_synthetic_session_state():
    registry = MockSessionRegistry()
    snapshot = registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload(),
        event_id="sync-event-0001",
    )
    assert snapshot.scope_ref == "org-alpha"
    assert snapshot.session_id == "case-session-100"
    assert len(snapshot.turns) == 1
    assert snapshot.turns[0].event_id == "sync-event-0001"
    assert snapshot.simulation_only is True
    assert snapshot.persistence_performed is False


def test_sync_returns_only_requested_session_not_other_sessions():
    registry = MockSessionRegistry()
    registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload("case-session-101"),
        event_id="sync-event-0101",
    )
    registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload("case-session-202"),
        event_id="sync-event-0202",
    )
    result = registry.snapshot(
        trusted_scope_ref="org-alpha", session_id="case-session-202"
    )
    assert [turn.event_id for turn in result.turns] == ["sync-event-0202"]


def test_same_session_id_is_isolated_between_trusted_scopes():
    registry = MockSessionRegistry()
    registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload("shared-session-1"),
        event_id="alpha-event-0001",
    )
    registry.sync(
        trusted_scope_ref="org-bravo",
        payload=payload("shared-session-1"),
        event_id="bravo-event-0001",
    )
    alpha = registry.snapshot(
        trusted_scope_ref="org-alpha", session_id="shared-session-1"
    )
    bravo = registry.snapshot(
        trusted_scope_ref="org-bravo", session_id="shared-session-1"
    )
    assert [turn.event_id for turn in alpha.turns] == ["alpha-event-0001"]
    assert [turn.event_id for turn in bravo.turns] == ["bravo-event-0001"]


def test_untrusted_tenant_or_role_claims_are_rejected():
    registry = MockSessionRegistry()
    with pytest.raises(ValidationError):
        registry.sync(
            trusted_scope_ref="org-alpha",
            payload=payload(organization_id="org-bravo", role="admin"),
            event_id="sync-event-0003",
        )


def test_reset_removes_only_exact_scoped_session():
    registry = MockSessionRegistry()
    registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload("shared-session-2"),
        event_id="alpha-event-0002",
    )
    registry.sync(
        trusted_scope_ref="org-bravo",
        payload=payload("shared-session-2"),
        event_id="bravo-event-0002",
    )
    assert registry.reset(
        trusted_scope_ref="org-alpha",
        payload={"session_id": "shared-session-2", "session_type": "person"},
    )
    assert registry.snapshot(
        trusted_scope_ref="org-alpha", session_id="shared-session-2"
    ).turns == ()
    assert [turn.event_id for turn in registry.snapshot(
        trusted_scope_ref="org-bravo", session_id="shared-session-2"
    ).turns] == ["bravo-event-0002"]


def test_reset_rejects_scope_claims_inside_untrusted_payload():
    registry = MockSessionRegistry()
    with pytest.raises(ValidationError):
        registry.reset(
            trusted_scope_ref="org-alpha",
            payload={
                "session_id": "shared-session-3",
                "session_type": "person",
                "organization_id": "org-bravo",
            },
        )


def test_reset_unknown_session_is_a_noop():
    registry = MockSessionRegistry()
    assert not registry.reset(
        trusted_scope_ref="org-alpha",
        payload={"session_id": "unknown-session-1", "session_type": "person"},
    )


def test_scope_is_mandatory_and_validated():
    registry = MockSessionRegistry()
    with pytest.raises(ValueError):
        registry.snapshot(trusted_scope_ref="../bad", session_id="case-session-100")


def test_session_and_turn_limits_are_bounded():
    registry = MockSessionRegistry(max_sessions=1, max_turns_per_session=1)
    registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload(),
        event_id="sync-event-0004",
    )
    snapshot = registry.sync(
        trusted_scope_ref="org-alpha",
        payload=payload(),
        event_id="sync-event-0005",
    )
    assert [turn.event_id for turn in snapshot.turns] == ["sync-event-0005"]
    with pytest.raises(RuntimeError):
        registry.sync(
            trusted_scope_ref="org-alpha",
            payload=payload("another-session-1"),
            event_id="sync-event-0006",
        )


def test_sync_collector_keeps_distinct_replies_and_latest_stream_snapshot():
    collector = MockSyncCollector()
    collector.add([{"type": "Plain", "text": "First independent reply"}])
    collector.add(
        [{"type": "Plain", "text": "Draft"}],
        stream_key="stream-reply-1",
    )
    collector.add(
        [{"type": "Plain", "text": "Draft updated"}],
        stream_key="stream-reply-1",
    )
    collector.add(
        [{"type": "Plain", "text": "Second independent reply"}],
    )
    assert [part["text"] for part in collector.parts] == [
        "First independent reply",
        "Draft updated",
        "Second independent reply",
    ]


def test_sync_collector_closes_stream_key_after_final_snapshot():
    collector = MockSyncCollector()
    collector.add(
        [{"type": "Plain", "text": "First stream completed"}],
        stream_key="stream-reply-2",
        closes_stream=True,
    )
    collector.add(
        [{"type": "Plain", "text": "A later reply with same key"}],
        stream_key="stream-reply-2",
    )
    assert [part["text"] for part in collector.parts] == [
        "First stream completed",
        "A later reply with same key",
    ]


def test_sync_collector_rejects_non_plain_or_extra_message_fields():
    collector = MockSyncCollector()
    with pytest.raises(ValidationError):
        collector.add([{"type": "Image", "url": "https://invalid.example/image.png"}])
