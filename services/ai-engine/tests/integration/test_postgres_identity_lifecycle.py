"""Real DB-API integration tests; only run against ephemeral CI PostgreSQL."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import UUID

import psycopg
import pytest

from jusoor_ai_engine.identity_lifecycle import (
    HmacActorHasher,
    IdentityLifecycleService,
    LifecycleAuditEvent,
    LifecycleError,
)
from jusoor_ai_engine.identity_resolver import VerifiedIdentity
from jusoor_ai_engine.postgres_identity_lifecycle_repository import (
    PostgresIdentityLifecycleRepository,
)
from jusoor_ai_engine.postgres_identity_repository import PostgresIdentityRepository

pytestmark = pytest.mark.skipif(
    not os.getenv("JUSOOR_TEST_DSN"),
    reason="requires the isolated PostgreSQL CI service",
)

ORG = "20000000-0000-4000-8000-000000000001"
ADMIN = "00000000-0000-4000-8000-000000000011"
MEMBER = "00000000-0000-4000-8000-000000000012"
APPROVER = "00000000-0000-4000-8000-000000000013"
ROLLBACK_MEMBER = "00000000-0000-4000-8000-000000000014"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def connect():
    return psycopg.connect(os.environ["JUSOOR_TEST_DSN"])


def writer_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_identity_writer")
    return conn


def reader_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_identity_reader")
    return conn


def ensure_active_member(user_id, role="field_agent"):
    with connect() as conn:
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES (%s, %s, %s, 'active', %s, %s, %s)
               ON CONFLICT (organization_id, user_id) DO UPDATE
                 SET role = EXCLUDED.role, status = 'active',
                     approved_by = EXCLUDED.approved_by,
                     approved_at = EXCLUDED.approved_at""",
            (ORG, user_id, role, ADMIN, ADMIN, NOW),
        )


class ProofVerifier:
    def verify(self, platform, bot_ref, actor_ref, proof_token):
        return (
            platform == "telegram" and bot_ref == "bot-integration"
            and actor_ref.startswith("tg-actor-") and proof_token == "proof-once"
        )


@pytest.fixture()
def service_and_repository():
    with connect() as conn:
        conn.execute(
            "INSERT INTO auth.users(id) VALUES (%s), (%s), (%s), (%s) ON CONFLICT DO NOTHING",
            (ADMIN, MEMBER, APPROVER, ROLLBACK_MEMBER),
        )
        conn.execute(
            "INSERT INTO public.organizations(id) VALUES (%s) ON CONFLICT DO NOTHING",
            (ORG,),
        )
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES (%s, %s, 'system_admin', 'active', %s, %s, %s)
               ON CONFLICT (organization_id, user_id) DO NOTHING""",
            (ORG, ADMIN, ADMIN, APPROVER, NOW),
        )
    repo = PostgresIdentityLifecycleRepository(writer_connection)
    service = IdentityLifecycleService(
        repo, HmacActorHasher(b"integration-test-key-material-32bytes"),
        ProofVerifier(), clock=lambda: NOW,
    )
    return service, repo


def ident(subject, role):
    return VerifiedIdentity(subject_ref=subject, organization_ref=ORG, role=role)


def test_full_membership_and_channel_lifecycle_is_transactional(service_and_repository):
    service, repo = service_and_repository
    admin = ident(ADMIN, "system_admin")
    member = ident(MEMBER, "field_agent")

    invited = service.invite_member(admin, ORG, MEMBER, "field_agent")
    assert invited.status == "invited"
    assert UUID(invited.membership_ref)

    active = service.approve_membership(admin, invited.membership_ref)
    assert active.status == "active" and active.approved_by == ADMIN

    pending = service.request_channel_binding(
        member, "telegram", "bot-integration", "tg-actor-opaque"
    )
    assert pending.status == "pending"
    assert "tg-actor-opaque" not in repr(pending)

    bound = service.confirm_channel_binding(
        member, pending.binding_ref, "tg-actor-opaque", "proof-once"
    )
    assert bound.status == "active"

    revoked_binding = service.revoke_channel_binding(member, pending.binding_ref)
    assert revoked_binding.status == "revoked"

    suspended = service.suspend_membership(admin, invited.membership_ref, "access_review")
    assert suspended.status == "suspended"
    revoked = service.revoke_membership(admin, invited.membership_ref, "security_concern")
    assert revoked.status == "revoked"

    with connect() as conn:
        rows = conn.execute(
            """SELECT action, resource_ref, reason_code
               FROM public.identity_lifecycle_audit WHERE organization_id = %s""",
            (ORG,),
        ).fetchall()
        assert {row[0] for row in rows} >= {
            "membership_invited", "membership_activated",
            "channel_binding_requested", "channel_binding_activated",
            "channel_binding_revoked", "membership_suspended",
            "membership_revoked",
        }
        assert conn.execute(
            """SELECT count(*) FROM public.identity_lifecycle_audit
               WHERE organization_id = %s AND reason_code IN ('access_review', 'security_concern')""",
            (ORG,),
        ).fetchone()[0] >= 2
        assert conn.execute(
            """SELECT status FROM public.organization_memberships
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, MEMBER),
        ).fetchone()[0] == "revoked"
        assert conn.execute(
            """SELECT status FROM public.channel_bindings
               WHERE id = %s""",
            (pending.binding_ref,),
        ).fetchone()[0] == "revoked"
    assert repo.get_membership(invited.membership_ref).status == "revoked"


def test_failed_audit_validation_rolls_back_membership_insert(service_and_repository):
    _, repo = service_and_repository
    event = LifecycleAuditEvent(
        event_ref="evt-rollback-proof",
        action="membership_invited",
        organization_ref=ORG,
        actor_ref="not-a-uuid",
        target_ref=ROLLBACK_MEMBER,
        resource_ref="pending-membership",
        occurred_at=NOW,
    )
    with pytest.raises(LifecycleError, match="invalid identity reference"):
        repo.create_invited_membership(
            ORG, ROLLBACK_MEMBER, "field_agent", ADMIN, event
        )
    with connect() as conn:
        count = conn.execute(
            """SELECT count(*) FROM public.organization_memberships
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, ROLLBACK_MEMBER),
        ).fetchone()[0]
        assert count == 0


def test_binding_revocation_rechecks_active_membership_inside_transaction(service_and_repository):
    service, repo = service_and_repository
    ensure_active_member(MEMBER)
    member = ident(MEMBER, "field_agent")
    pending = service.request_channel_binding(
        member, "telegram", "bot-integration", "tg-actor-suspended"
    )
    active = service.confirm_channel_binding(
        member, pending.binding_ref, "tg-actor-suspended", "proof-once"
    )
    assert active.status == "active"

    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships
               SET status = 'suspended' WHERE organization_id = %s AND user_id = %s""",
            (ORG, MEMBER),
        )

    event = LifecycleAuditEvent(
        event_ref="evt-suspended-revoke",
        action="channel_binding_revoked",
        organization_ref=ORG,
        actor_ref=MEMBER,
        target_ref=MEMBER,
        resource_ref=pending.binding_ref,
        occurred_at=NOW,
        reason_code="user_request",
    )
    with pytest.raises(LifecycleError, match="authorization failed"):
        repo.revoke_binding(pending.binding_ref, event)

    with connect() as conn:
        status = conn.execute(
            "SELECT status FROM public.channel_bindings WHERE id = %s",
            (pending.binding_ref,),
        ).fetchone()[0]
    assert status == "active"


def test_system_admin_can_revoke_member_binding_transactionally(service_and_repository):
    service, repo = service_and_repository
    ensure_active_member(MEMBER)
    member = ident(MEMBER, "field_agent")
    pending = service.request_channel_binding(
        member, "telegram", "bot-integration", "tg-actor-admin"
    )
    service.confirm_channel_binding(
        member, pending.binding_ref, "tg-actor-admin", "proof-once"
    )
    event = LifecycleAuditEvent(
        event_ref="evt-admin-revoke",
        action="channel_binding_revoked",
        organization_ref=ORG,
        actor_ref=ADMIN,
        target_ref=MEMBER,
        resource_ref=pending.binding_ref,
        occurred_at=NOW,
        reason_code="administrative_cleanup",
    )

    result = repo.revoke_binding(pending.binding_ref, event)

    assert result.status == "revoked"
    with connect() as conn:
        audit = conn.execute(
            """SELECT action, actor_user_id, target_user_id
               FROM public.identity_lifecycle_audit WHERE event_ref = %s""",
            ("evt-admin-revoke",),
        ).fetchone()
    assert audit[0] == "channel_binding_revoked"
    assert str(audit[1]) == ADMIN
    assert str(audit[2]) == MEMBER


def test_read_only_binding_inventory_enforces_live_membership_and_admin_scope(service_and_repository):
    reader_org = "20000000-0000-4000-8000-000000000002"
    with connect() as conn:
        conn.execute(
            "INSERT INTO public.organizations(id) VALUES (%s) ON CONFLICT DO NOTHING",
            (reader_org,),
        )
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES (%s, %s, 'system_admin', 'active', %s, %s, %s),
                      (%s, %s, 'field_agent', 'active', %s, %s, %s),
                      (%s, %s, 'field_agent', 'active', %s, %s, %s)
               ON CONFLICT (organization_id, user_id) DO NOTHING""",
            (reader_org, ADMIN, ADMIN, ADMIN, NOW,
             reader_org, MEMBER, ADMIN, ADMIN, NOW,
             reader_org, APPROVER, ADMIN, ADMIN, NOW),
        )
        conn.execute(
            """INSERT INTO public.channel_bindings
               (organization_id, user_id, platform, bot_ref, actor_ref_hash,
                status, activated_by, activated_at)
               VALUES
               (%s, %s, 'telegram', 'bot-reader-test', %s, 'active', %s, %s),
               (%s, %s, 'telegram', 'bot-reader-test', %s, 'active', %s, %s)
               ON CONFLICT (platform, bot_ref, actor_ref_hash) DO NOTHING""",
            (reader_org, MEMBER, "b" * 64, MEMBER, NOW,
             reader_org, APPROVER, "c" * 64, APPROVER, NOW),
        )
    repository = PostgresIdentityRepository(reader_connection)

    member_items = repository.list_bindings_for_organization(reader_org, MEMBER)
    admin_items = repository.list_bindings_for_organization(reader_org, ADMIN)
    assert len(member_items) == 1
    assert member_items[0].subject_ref == MEMBER
    assert len(admin_items) == 2

    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (reader_org, APPROVER),
        )
    inactive_items = repository.list_bindings_for_organization(reader_org, APPROVER)
    assert inactive_items == []


STATE_MEMBER = "00000000-0000-4000-8000-000000000015"


def test_membership_transition_rollback_and_no_reactivation(service_and_repository):
    service, repo = service_and_repository
    with connect() as conn:
        conn.execute(
            "INSERT INTO auth.users(id) VALUES (%s) ON CONFLICT DO NOTHING",
            (STATE_MEMBER,),
        )

    admin = ident(ADMIN, "system_admin")
    invited = service.invite_member(admin, ORG, STATE_MEMBER, "field_agent")
    assert invited.status == "invited"

    # A failure while writing the audit row must roll back the state change.
    invalid_audit = LifecycleAuditEvent(
        event_ref="evt-invalid-transition-audit",
        action="membership_activated",
        organization_ref=ORG,
        actor_ref="not-a-uuid",
        target_ref=STATE_MEMBER,
        resource_ref=invited.membership_ref,
        occurred_at=NOW,
    )
    with pytest.raises(LifecycleError, match="invalid identity reference"):
        repo.activate_membership(invited.membership_ref, ADMIN, NOW, invalid_audit)
    assert repo.get_membership(invited.membership_ref).status == "invited"

    active = service.approve_membership(admin, invited.membership_ref)
    assert active.status == "active"

    invalid_suspend_audit = LifecycleAuditEvent(
        event_ref="evt-invalid-suspend-audit",
        action="membership_suspended",
        organization_ref=ORG,
        actor_ref="not-a-uuid",
        target_ref=STATE_MEMBER,
        resource_ref=invited.membership_ref,
        occurred_at=NOW,
        reason_code="access_review",
    )
    with pytest.raises(LifecycleError, match="invalid identity reference"):
        repo.transition_membership(
            invited.membership_ref, "suspended", invalid_suspend_audit
        )
    assert repo.get_membership(invited.membership_ref).status == "active"

    suspended = service.suspend_membership(
        admin, invited.membership_ref, "access_review"
    )
    assert suspended.status == "suspended"

    # The repository enforces a one-way lifecycle; suspended/revoked rows
    # cannot be silently reactivated through the writer adapter.
    with pytest.raises(LifecycleError, match="transition is not allowed"):
        repo.activate_membership(invited.membership_ref, ADMIN, NOW, invalid_audit)
    assert repo.get_membership(invited.membership_ref).status == "suspended"

    revoked = service.revoke_membership(
        admin, invited.membership_ref, "security_concern"
    )
    assert revoked.status == "revoked"
    with pytest.raises(LifecycleError, match="transition is not allowed"):
        repo.activate_membership(invited.membership_ref, ADMIN, NOW, invalid_audit)
    assert repo.get_membership(invited.membership_ref).status == "revoked"
