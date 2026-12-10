from datetime import datetime, timedelta, timezone

from jusoor_ai_engine.channel_linking import (
    ChannelLinkService, LinkChallenge, LinkCompletion, VerifiedLinkAccount,
)
from jusoor_ai_engine.identity_lifecycle import HmacActorHasher

NOW = datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc)
IDENTITY = VerifiedLinkAccount(
    subject_ref="00000000-0000-4000-8000-000000000001",
    organization_ref="10000000-0000-4000-8000-000000000001",
    role="field_agent",
)
PEPPER = b"test-channel-link-pepper-material-32-bytes-minimum"


class FakeRepository:
    def __init__(self):
        self.challenges = {}
        self.bindings = []

    def create_challenge(self, challenge: LinkChallenge):
        assert challenge.challenge_hash not in self.challenges
        self.challenges[challenge.challenge_hash] = challenge

    def consume_and_create_binding(
        self, *, challenge_hash, platform, bot_ref, actor_ref_hash,
        private_chat, now, max_attempts,
    ):
        item = self.challenges.get(challenge_hash)
        if item is None:
            return LinkCompletion("invalid")
        if not private_chat:
            return LinkCompletion("invalid")
        if item.expires_at <= now:
            return LinkCompletion("expired")
        if item.platform != platform or item.bot_ref != bot_ref:
            return LinkCompletion("scope_mismatch")
        if challenge_hash in {x["hash"] for x in self.bindings}:
            return LinkCompletion("replayed")
        self.bindings.append({"hash": challenge_hash, "actor_hash": actor_ref_hash})
        return LinkCompletion("linked", "binding-test-id")


def service(repo, now=lambda: NOW):
    return ChannelLinkService(
        repo, HmacActorHasher(b"actor-hash-test-secret-material-32-bytes"),
        PEPPER, clock=now,
    )


def test_issue_returns_one_time_token_but_persists_only_hmac_digest():
    repo = FakeRepository()
    token = service(repo).issue(IDENTITY, platform="telegram", bot_ref="bot-main")
    assert token not in str(repo.challenges)
    assert len(repo.challenges) == 1
    stored = next(iter(repo.challenges))
    assert stored != token
    assert len(stored) == 64


def test_issue_does_not_require_an_existing_channel_binding():
    repo = FakeRepository()
    account = VerifiedLinkAccount(
        subject_ref=IDENTITY.subject_ref,
        organization_ref=IDENTITY.organization_ref,
        role="field_agent",
        membership_active=True,
    )
    assert service(repo).issue(account, platform="telegram", bot_ref="bot-main")


def test_inactive_account_cannot_issue_link_challenge():
    repo = FakeRepository()
    account = VerifiedLinkAccount(
        subject_ref=IDENTITY.subject_ref,
        organization_ref=IDENTITY.organization_ref,
        role="field_agent",
        membership_active=False,
    )
    try:
        service(repo).issue(account, platform="telegram", bot_ref="bot-main")
        assert False, "inactive membership must be denied"
    except ValueError:
        pass


def test_private_chat_link_creates_binding_with_actor_digest_only():
    repo = FakeRepository()
    svc = service(repo)
    token = svc.issue(IDENTITY, platform="telegram", bot_ref="bot-main")
    result = svc.complete_from_trusted_webhook(
        token, platform="telegram", bot_ref="bot-main",
        raw_actor_ref="raw-telegram-user-123", private_chat=True,
    )
    assert result.status == "linked"
    assert repo.bindings[0]["actor_hash"] != "raw-telegram-user-123"


def test_group_chat_and_wrong_bot_scope_are_rejected():
    repo = FakeRepository()
    svc = service(repo)
    token = svc.issue(IDENTITY, platform="telegram", bot_ref="bot-main")
    assert svc.complete_from_trusted_webhook(
        token, platform="telegram", bot_ref="bot-main",
        raw_actor_ref="actor-123", private_chat=False,
    ).status == "invalid"
    assert svc.complete_from_trusted_webhook(
        token, platform="telegram", bot_ref="other-bot",
        raw_actor_ref="actor-123", private_chat=True,
    ).status == "scope_mismatch"


def test_expired_challenge_is_rejected():
    repo = FakeRepository()
    token = service(repo).issue(IDENTITY, platform="telegram", bot_ref="bot-main")
    later = NOW + timedelta(minutes=6)
    result = service(repo, lambda: later).complete_from_trusted_webhook(
        token, platform="telegram", bot_ref="bot-main",
        raw_actor_ref="actor-123", private_chat=True,
    )
    assert result.status == "expired"


def test_invalid_token_shape_fails_closed():
    repo = FakeRepository()
    result = service(repo).complete_from_trusted_webhook(
        "tiny", platform="telegram", bot_ref="bot-main",
        raw_actor_ref="actor-123", private_chat=True,
    )
    assert result.status == "invalid"
