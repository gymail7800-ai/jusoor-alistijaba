import pytest
from pydantic import ValidationError

from jusoor_ai_engine.identity_resolver import (
    ChannelBinding, ChannelContext, IdentityResolutionResult, MembershipRecord,
    TokenClaims, resolve_identity,
)


SUBJECT = "subject-001"
ORG_A = "org-alpha"
ACTOR_HASH = "a" * 64


class FakeVerifier:
    def __init__(self, claims=None):
        self.claims = claims
        self.seen_tokens = []
    def verify(self, bearer_token):
        self.seen_tokens.append(bearer_token)
        return self.claims


class FakeMemberships:
    def __init__(self, rows):
        self.rows = rows
    def list_for_subject(self, subject_ref):
        return [r for r in self.rows if r.subject_ref == subject_ref]


class FakeBindings:
    def __init__(self, binding):
        self.binding = binding
    def find_binding(self, platform, bot_ref, actor_ref_hash):
        b = self.binding
        if b and (b.platform, b.bot_ref, b.actor_ref_hash) == (
            platform, bot_ref, actor_ref_hash
        ):
            return b
        return None


def claims(subject=SUBJECT):
    return TokenClaims(
        subject_ref=subject, issuer="https://issuer.invalid",
        audience="jusoor-gateway-test", expires_at=2000000000,
    )


def membership(org=ORG_A, active=True, role="field_agent"):
    return MembershipRecord(
        subject_ref=SUBJECT, organization_ref=org, role=role, active=active,
    )


def binding(subject=SUBJECT, active=True, **overrides):
    data = {
        "platform": "telegram", "bot_ref": "bot-001",
        "actor_ref_hash": ACTOR_HASH, "subject_ref": subject, "active": active,
    }
    data.update(overrides)
    return ChannelBinding(**data)


def channel(**overrides):
    data = {
        "platform": "telegram", "bot_ref": "bot-001",
        "actor_ref_hash": ACTOR_HASH,
    }
    data.update(overrides)
    return ChannelContext(**data)


def resolve(rows=None, bound=None, token_claims=None, **kwargs):
    return resolve_identity(
        "test-bearer-token", channel(),
        token_verifier=FakeVerifier(token_claims if token_claims is not None else claims()),
        memberships=FakeMemberships(rows if rows is not None else [membership()]),
        bindings=FakeBindings(bound if bound is not None else binding()),
        **kwargs,
    )


def test_valid_token_active_membership_and_exact_channel_binding_resolve():
    result = resolve()
    assert result.status == "resolved"
    assert result.identity.subject_ref == SUBJECT
    assert result.identity.organization_ref == ORG_A
    assert result.identity.role == "field_agent"
    assert result.identity.channel_binding_verified is True


def test_missing_or_invalid_token_is_denied():
    empty = resolve_identity(
        " ", channel(), token_verifier=FakeVerifier(claims()),
        memberships=FakeMemberships([membership()]),
        bindings=FakeBindings(binding()),
    )
    assert empty.status == "invalid_token"
    bad = resolve_identity(
        "bad-token", channel(), token_verifier=FakeVerifier(None),
        memberships=FakeMemberships([membership()]),
        bindings=FakeBindings(binding()),
    )
    assert bad.status == "invalid_token"


def test_no_membership_is_denied():
    assert resolve(rows=[]).status == "no_membership"


def test_multiple_memberships_require_trusted_selected_organization():
    rows = [membership(), membership(org="org-bravo")]
    assert resolve(rows=rows).status == "ambiguous_membership"
    selected = resolve(rows=rows, selected_organization_ref="org-bravo")
    assert selected.status == "resolved"
    assert selected.identity.organization_ref == "org-bravo"


def test_unknown_selected_organization_is_denied():
    rows = [membership()]
    result = resolve(rows=rows, selected_organization_ref="org-other")
    assert result.status == "no_membership"


def test_inactive_membership_is_denied():
    assert resolve(rows=[membership(active=False)]).status == "inactive_membership"


@pytest.mark.parametrize("overrides", [
    {"platform": "web"},
    {"bot_ref": "other-bot"},
    {"actor_ref_hash": "b" * 64},
    {"subject_ref": "other-subject"},
])
def test_mismatched_channel_binding_is_denied(overrides):
    result = resolve(bound=binding(**overrides))
    assert result.status == "channel_not_bound" if overrides.get("active") is False else result.status in {
        "channel_not_bound", "binding_mismatch"
    }


def test_inactive_binding_is_denied():
    assert resolve(bound=binding(active=False)).status == "channel_not_bound"


def test_channel_context_rejects_client_identity_and_role_claims():
    with pytest.raises(ValidationError):
        ChannelContext(**{
            "platform": "telegram", "bot_ref": "bot-001",
            "actor_ref_hash": ACTOR_HASH, "role": "system_admin",
            "organization_ref": "org-alpha", "subject_ref": SUBJECT,
        })


def test_binding_is_tied_to_bot_and_platform_not_just_actor():
    other = ChannelContext(
        platform="http_bot", bot_ref="bot-001", actor_ref_hash=ACTOR_HASH
    )
    result = resolve_identity(
        "token", other, token_verifier=FakeVerifier(claims()),
        memberships=FakeMemberships([membership()]),
        bindings=FakeBindings(binding()),
    )
    assert result.status == "channel_not_bound"


def test_verifier_failure_fails_closed_without_exposing_exception():
    class BrokenVerifier:
        def verify(self, token):
            raise RuntimeError("secret token leaked in exception")
    result = resolve_identity(
        "sensitive-token", channel(), token_verifier=BrokenVerifier(),
        memberships=FakeMemberships([membership()]),
        bindings=FakeBindings(binding()),
    )
    assert result.status == "invalid_token"
    assert "sensitive-token" not in result.model_dump_json()


def test_no_token_or_raw_actor_is_in_resolution_result():
    result = resolve()
    rendered = result.model_dump_json()
    assert "test-bearer-token" not in rendered
    assert ACTOR_HASH not in rendered


def test_repository_failure_fails_closed():
    class BrokenRepo:
        def list_for_subject(self, subject_ref):
            raise RuntimeError("private backend detail")
    result = resolve_identity(
        "token", channel(), token_verifier=FakeVerifier(claims()),
        memberships=BrokenRepo(), bindings=FakeBindings(binding()),
    )
    assert result.status == "no_membership"
