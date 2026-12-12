from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from jusoor_ai_engine.channel_sessions import AuthorizedChannelSession
from jusoor_ai_engine.gateway_identity_runtime import (
    GatewayIdentityRuntime,
    PostgresSessionPrincipalResolver,
)
from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
from jusoor_ai_engine.identity_resolver import (
    ChannelBinding, MembershipRecord, TokenClaims,
)

ISSUER = "https://example-project.supabase.co/auth/v1"
SUBJECT = "00000000-0000-4000-8000-000000000011"
ORG = "10000000-0000-4000-8000-000000000001"
BOT = "telegram-main"
ACTOR = "actor-private-987654"


class VerifiedToken:
    def verify(self, token):
        return TokenClaims(
            subject_ref=SUBJECT, issuer=ISSUER,
            audience="authenticated", expires_at=2_000_000_000,
        ) if token == "valid-token" else None


class Memberships:
    def list_for_subject(self, subject_ref):
        assert subject_ref == SUBJECT
        return [MembershipRecord(
            subject_ref=SUBJECT, organization_ref=ORG,
            role="field_agent", active=True,
        )]


class Bindings:
    def __init__(self, binding):
        self.binding = binding
    def find_binding(self, platform, bot_ref, actor_ref_hash):
        if (platform, bot_ref, actor_ref_hash) == (
            self.binding.platform, self.binding.bot_ref, self.binding.actor_ref_hash
        ):
            return self.binding
        return None


def runtime():
    hasher = HmacActorHasher(b"runtime-test-secret-material-at-least-32-bytes")
    digest = hasher.digest("telegram", BOT, ACTOR)
    binding = ChannelBinding(
        platform="telegram", bot_ref=BOT, actor_ref_hash=digest,
        subject_ref=SUBJECT, active=True,
    )
    return GatewayIdentityRuntime(
        token_verifier=VerifiedToken(), memberships=Memberships(),
        bindings=Bindings(binding), actor_hasher=hasher,
    )


def test_runtime_hashes_trusted_channel_actor_and_resolves_verified_identity():
    result = runtime().resolve_channel_actor(
        "valid-token", platform="telegram", bot_ref=BOT, raw_actor_ref=ACTOR,
    )
    assert result.status == "resolved"
    assert result.identity.subject_ref == SUBJECT
    assert result.identity.organization_ref == ORG
    assert result.identity.role == "field_agent"
    assert ACTOR not in result.model_dump_json()


def test_runtime_rejects_invalid_token_and_invalid_channel_context():
    service = runtime()
    assert service.resolve_channel_actor(
        "bad-token", platform="telegram", bot_ref=BOT, raw_actor_ref=ACTOR,
    ).status == "invalid_token"
    assert service.resolve_channel_actor(
        "valid-token", platform="telegram", bot_ref="", raw_actor_ref=ACTOR,
    ).status == "invalid_context"


def test_runtime_does_not_accept_client_supplied_role_or_subject_fields():
    result = runtime().resolve_channel_actor(
        "valid-token", platform="telegram", bot_ref=BOT, raw_actor_ref=ACTOR,
    )
    assert "role" not in result.model_dump()
    assert "subject_ref" in result.identity.model_dump()



def authorized_session(organization=ORG):
    now = datetime.now(timezone.utc)
    return AuthorizedChannelSession(
        session_ref=str(uuid4()),
        organization_ref=organization,
        subject_ref=SUBJECT,
        binding_ref=str(uuid4()),
        platform="telegram",
        bot_ref=BOT,
        created_at=now,
        last_activity_at=now,
        expires_at=now + timedelta(hours=1),
        idle_expires_at=now + timedelta(minutes=20),
    )


def test_session_principal_resolver_scopes_membership_to_bound_organization():
    other_org = "10000000-0000-4000-8000-000000000002"

    class MultiOrganizationMemberships:
        def list_for_subject(self, subject_ref):
            assert subject_ref == SUBJECT
            return [
                MembershipRecord(
                    subject_ref=SUBJECT, organization_ref=other_org,
                    role="reviewer", active=True,
                ),
                MembershipRecord(
                    subject_ref=SUBJECT, organization_ref=ORG,
                    role="field_agent", active=True,
                ),
            ]

    principal = PostgresSessionPrincipalResolver(
        MultiOrganizationMemberships()
    ).resolve_for_session(authorized_session())

    assert principal.subject_ref == SUBJECT
    assert principal.organization_ref == ORG
    assert principal.role == "field_agent"
    assert principal.membership_active is True
    assert principal.channel_binding_verified is True


def test_session_principal_resolver_denies_inactive_or_ambiguous_tenant_membership():
    class InactiveMemberships:
        def list_for_subject(self, subject_ref):
            return [
                MembershipRecord(
                    subject_ref=SUBJECT, organization_ref=ORG,
                    role="field_agent", active=False,
                ),
            ]

    class AmbiguousMemberships:
        def list_for_subject(self, subject_ref):
            return [
                MembershipRecord(
                    subject_ref=SUBJECT, organization_ref=ORG,
                    role="field_agent", active=True,
                ),
                MembershipRecord(
                    subject_ref=SUBJECT, organization_ref=ORG,
                    role="reviewer", active=True,
                ),
            ]

    with pytest.raises(ValueError, match="active organization membership"):
        PostgresSessionPrincipalResolver(
            InactiveMemberships()
        ).resolve_for_session(authorized_session())
    with pytest.raises(ValueError, match="active organization membership"):
        PostgresSessionPrincipalResolver(
            AmbiguousMemberships()
        ).resolve_for_session(authorized_session())
