from datetime import datetime, timedelta, timezone

import pytest

from jusoor_ai_engine.channel_sessions import (
    HmacUpstreamSessionHasher,
    SessionError,
)


def test_upstream_session_hash_is_stable_and_scoped_to_platform_and_bot():
    hasher = HmacUpstreamSessionHasher(b"session-hash-key-material-32-bytes")
    first = hasher.digest("http_bot", "bot-main", "upstream-session-123")
    assert first == hasher.digest("http_bot", "bot-main", "upstream-session-123")
    assert first != hasher.digest("telegram", "bot-main", "upstream-session-123")
    assert first != hasher.digest("http_bot", "other-bot", "upstream-session-123")
    assert len(first) == 64
    assert "upstream-session-123" not in first


@pytest.mark.parametrize("secret", [b"", b"short"])
def test_session_hasher_rejects_weak_key(secret):
    with pytest.raises(ValueError):
        HmacUpstreamSessionHasher(secret)
