"""Transactional approval integration tests against ephemeral PostgreSQL only."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from uuid import uuid4

from jusoor_ai_engine.channel_sessions import (
    HmacUpstreamSessionHasher,
    PostgresChannelSessionRepository,
)
from jusoor_ai_engine.gateway_bootstrap import (
    GatewayRuntimeDependencies,
    mount_gateway_runtime,
)
from jusoor_ai_engine.identity_lifecycle import HmacActorHasher
from jusoor_ai_engine.postgres_identity_repository import PostgresIdentityRepository
from jusoor_ai_engine.supabase_auth_middleware import PostgresTrustedIdentityResolver

from jusoor_ai_engine.approval_workflow import (
    ApprovalActor,
    ApprovalError,
    HumanApprovalService,
)
from jusoor_ai_engine.postgres_approval_repository import (
    HmacApprovalDigest,
    PostgresApprovalRepository,
)
from jusoor_ai_engine.gateway_policy import TrustedPrincipal
from jusoor_ai_engine.channel_sessions import AuthorizedChannelSession
from jusoor_ai_engine.gateway_execution import ExecutionIntent, GatewayExecutionService
from jusoor_ai_engine.execution_status_repository import PostgresExecutionStatusRepository
from jusoor_ai_engine.execution_authorization import PostgresExecutionAuthorizationGuard
from jusoor_ai_engine.execution_outbox import (
    ExecutionHandlerResult, ExecutionReconciliationResult,
    PostgresExecutionOutboxWorker,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("JUSOOR_TEST_DSN"),
    reason="requires isolated PostgreSQL CI service",
)

ORG = "10000000-0000-4000-8000-000000000001"
REQUESTER = "00000000-0000-4000-8000-000000000001"
LEGACY_USER = "00000000-0000-4000-8000-000000000002"
REVIEWER = "00000000-0000-4000-8000-000000000003"
DONOR = "00000000-0000-4000-8000-000000000004"
OTHER_ORG = "10000000-0000-4000-8000-000000000002"
CHANNEL_BINDING = "20000000-0000-4000-8000-000000000002"
CHANNEL_SESSION = "20000000-0000-4000-8000-000000000001"
NOW = datetime.now(timezone.utc)


def connect():
    return psycopg.connect(os.environ["JUSOOR_TEST_DSN"])


def approval_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_approval_service")
    return conn


def execution_authorizer_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_execution_authorizer")
    return conn


def execution_worker_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_execution_worker")
    return conn


def actor(subject, role, organization=ORG):
    return ApprovalActor(
        subject_ref=subject, organization_ref=organization,
        role=role, membership_active=True,
    )


def gateway_actor(subject, role, organization=ORG):
    return TrustedPrincipal(
        subject_ref=subject, organization_ref=organization, role=role,
        authentication_method="supabase_jwt", membership_active=True,
        channel_binding_verified=True,
    )


def authorized_channel_session(*, organization=ORG, subject=REQUESTER):
    return AuthorizedChannelSession(
        session_ref=CHANNEL_SESSION, organization_ref=organization,
        subject_ref=subject, binding_ref=CHANNEL_BINDING,
        platform="http_bot", bot_ref="approval-test-bot",
        created_at=NOW, last_activity_at=NOW,
        expires_at=NOW + timedelta(hours=2),
        idle_expires_at=NOW + timedelta(minutes=20),
    )


@pytest.fixture()
def approval_service():
    with connect() as conn:
        # Keep each test isolated: older queued rows must not be claimed by a
        # later worker test in this same disposable PostgreSQL database.
        conn.execute("TRUNCATE TABLE public.gateway_execution_events, public.gateway_execution_outbox, public.gateway_approval_events, public.gateway_approval_requests")
        conn.execute(
            "INSERT INTO auth.users(id) VALUES (%s), (%s), (%s), (%s) ON CONFLICT DO NOTHING",
            (REQUESTER, REVIEWER, DONOR, "00000000-0000-4000-8000-000000000005"),
        )
        conn.execute(
            "INSERT INTO public.organizations(id) VALUES (%s) ON CONFLICT DO NOTHING",
            (OTHER_ORG,),
        )
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id, user_id, role, status, created_by, approved_by, approved_at)
               VALUES
               (%s, %s, 'reviewer', 'active', %s, %s, %s),
               (%s, %s, 'field_agent', 'active', %s, %s, %s),
               (%s, %s, 'donor', 'active', %s, %s, %s),
               (%s, %s, 'system_admin', 'active', %s, %s, %s),
               (%s, %s, 'reviewer', 'active', %s, %s, %s)
               ON CONFLICT (organization_id, user_id) DO UPDATE
                 SET role = EXCLUDED.role, status = 'active',
                     approved_by = EXCLUDED.approved_by,
                     approved_at = EXCLUDED.approved_at""",
            (ORG, REVIEWER, LEGACY_USER, LEGACY_USER, NOW,
             ORG, REQUESTER, LEGACY_USER, LEGACY_USER, NOW,
             ORG, DONOR, LEGACY_USER, LEGACY_USER, NOW,
             ORG, "00000000-0000-4000-8000-000000000005", LEGACY_USER, LEGACY_USER, NOW,
             OTHER_ORG, REVIEWER, LEGACY_USER, LEGACY_USER, NOW),
        )
        conn.execute(
            """INSERT INTO public.channel_bindings
               (id, organization_id, user_id, platform, bot_ref, actor_ref_hash,
                status, activated_at, activated_by)
               VALUES (%s, %s, %s, 'http_bot', 'approval-test-bot', %s,
                       'active', %s, %s)
               ON CONFLICT (id) DO UPDATE SET status='active', revoked_at=NULL,
                 organization_id=EXCLUDED.organization_id, user_id=EXCLUDED.user_id,
                 activated_at=EXCLUDED.activated_at""",
            (CHANNEL_BINDING, ORG, REQUESTER, "a" * 64, NOW, REQUESTER),
        )
        conn.execute(
            """INSERT INTO public.channel_sessions
               (id, organization_id, user_id, binding_id, platform, bot_ref,
                upstream_session_hash, status, created_at, last_activity_at,
                expires_at, idle_expires_at, revoked_at)
               VALUES (%s, %s, %s, %s, 'http_bot', 'approval-test-bot', %s,
                       'active', %s, %s, %s, %s, NULL)
               ON CONFLICT (id) DO UPDATE SET status='active', revoked_at=NULL,
                 organization_id=EXCLUDED.organization_id, user_id=EXCLUDED.user_id,
                 binding_id=EXCLUDED.binding_id, expires_at=EXCLUDED.expires_at,
                 idle_expires_at=EXCLUDED.idle_expires_at""",
            (CHANNEL_SESSION, ORG, REQUESTER, CHANNEL_BINDING, "b" * 64,
             NOW, NOW, NOW + timedelta(hours=2), NOW + timedelta(minutes=20)),
        )
    repo = PostgresApprovalRepository(approval_connection)
    digest = HmacApprovalDigest(b"integration-approval-key-material-32bytes")
    service = HumanApprovalService(repo, digest, clock=lambda: NOW)
    return service, repo, digest



def test_gateway_execution_uses_postgres_approval_and_outbox_atomically(approval_service):
    """Exercise the real gateway approval port against ephemeral PostgreSQL."""
    service, _, _ = approval_service
    message = "Submit synthetic case 200 for review"
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "case-200",
        message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))

    class PrincipalResolver:
        def resolve_for_session(self, _session):
            return gateway_actor(REQUESTER, "field_agent")

    class RecordAccess:
        def verify_access(self, principal, action, record_ref):
            assert principal.subject_ref == REQUESTER
            assert action == "submit_for_verification"
            assert record_ref == "case-200"
            return True

    class Classifier:
        def classify_request(self, principal, action, record_ref):
            return "deidentified"

    class NoInlineDispatch:
        def __init__(self):
            self.calls = []

        def dispatch(self, **kwargs):
            self.calls.append(kwargs)
            raise AssertionError("approval-gated action must never dispatch inline")

    dispatcher = NoInlineDispatch()
    principal_resolver = PrincipalResolver()
    gateway = GatewayExecutionService(
        principal_resolver=principal_resolver,
        record_access=RecordAccess(),
        data_classification=Classifier(),
        approvals=service,
        dispatcher=dispatcher,
    )
    authorized_session = AuthorizedChannelSession(
        session_ref=CHANNEL_SESSION,
        organization_ref=ORG,
        subject_ref=REQUESTER,
        binding_ref=CHANNEL_BINDING,
        platform="http_bot",
        bot_ref="approval-test-bot",
        created_at=NOW,
        last_activity_at=NOW,
        expires_at=NOW + timedelta(hours=2),
        idle_expires_at=NOW + timedelta(minutes=20),
    )
    intent = ExecutionIntent(
        organization_ref=ORG,
        action="submit_for_verification",
        record_ref="case-200",
    )

    first = gateway.execute(
        session=authorized_session, intent=intent, message_text=message
    )
    replay = gateway.execute(
        session=authorized_session, intent=intent, message_text=message
    )

    assert first.executed is False
    assert first.reason == "queued_for_execution"
    assert first.execution_status == "queued"
    assert replay.execution_ref == first.execution_ref
    assert replay.idempotency_key == first.idempotency_key
    assert replay.execution_status == "queued"
    assert dispatcher.calls == []

    with connect() as conn:
        approval = conn.execute(
            "SELECT status FROM public.gateway_approval_requests WHERE id = %s",
            (pending.approval_ref,),
        ).fetchone()
        outbox = conn.execute(
            """SELECT id, approval_id, idempotency_key, status
               FROM public.gateway_execution_outbox WHERE approval_id = %s""",
            (pending.approval_ref,),
        ).fetchall()
        events = conn.execute(
            """SELECT event_type FROM public.gateway_execution_events
               WHERE execution_id = %s""",
            (first.execution_ref,),
        ).fetchall()

    assert approval[0] == "consumed"
    assert len(outbox) == 1
    assert str(outbox[0][0]) == first.execution_ref
    assert str(outbox[0][1]) == pending.approval_ref
    assert outbox[0][2] == first.idempotency_key
    assert outbox[0][3] == "queued"
    assert [event[0] for event in events] == ["queued"]



@pytest.mark.parametrize(
    ("revoked_member", "new_role", "new_status"),
    [
        ("requester", "field_agent", "suspended"),
        ("approver", "field_agent", "active"),
        ("approver", "reviewer", "suspended"),
    ],
)
def test_worker_rechecks_current_membership_before_handler(
    approval_service, revoked_member, new_role, new_status
):
    """A queued approval is not durable authorization after membership changes."""
    service, _, _ = approval_service
    message = "Synthetic membership revocation test"
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "case-membership-recheck",
        message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    receipt = service.enqueue_approved_execution(
        requester=gateway_actor(REQUESTER, "field_agent"),
        organization_ref=ORG,
        action="submit_for_verification",
        record_ref="case-membership-recheck",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert receipt is not None and receipt.status == "queued"

    changed_user = REQUESTER if revoked_member == "requester" else REVIEWER
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships
               SET role = %s, status = %s
               WHERE organization_id = %s AND user_id = %s""",
            (new_role, new_status, ORG, changed_user),
        )

    authorizer = PostgresExecutionAuthorizationGuard(
        execution_authorizer_connection,
        record_access=lambda _job: True,
    )
    worker = PostgresExecutionOutboxWorker(execution_worker_connection)
    handler_calls = []
    outcome = worker.process_one(
        lambda job: (
            handler_calls.append(job)
            or ExecutionHandlerResult(
                succeeded=True, result_ref="must-not-be-created"
            )
        ),
        authorize=authorizer,
        now=NOW,
    )

    assert outcome == "failed"
    assert handler_calls == []
    with connect() as conn:
        row = conn.execute(
            """SELECT status, error_code FROM public.gateway_execution_outbox
               WHERE id = %s""",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("failed", "authorization_denied")




@pytest.mark.parametrize(
    "mutation",
    ["binding_revoked", "session_revoked", "session_expired", "cross_tenant_binding", "legacy_null_refs"],
)
def test_worker_rechecks_originating_channel_binding_and_session(approval_service, mutation):
    service, _, _ = approval_service
    message = "Synthetic channel lifecycle authorization test"
    pending = service.request(
        actor(REQUESTER, "field_agent"), "submit_for_verification",
        "case-channel-lifecycle", message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    receipt = service.enqueue_approved_execution(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG,
        action="submit_for_verification", record_ref="case-channel-lifecycle",
        message_text=message, channel_session=authorized_channel_session(),
    )
    assert receipt is not None

    with connect() as conn:
        if mutation == "binding_revoked":
            conn.execute(
                "UPDATE public.channel_bindings SET status='revoked', revoked_at=%s WHERE id=%s",
                (NOW, CHANNEL_BINDING),
            )
        elif mutation == "session_revoked":
            conn.execute(
                "UPDATE public.channel_sessions SET status='revoked', revoked_at=%s WHERE id=%s",
                (NOW, CHANNEL_SESSION),
            )
        elif mutation == "session_expired":
            conn.execute(
                """UPDATE public.channel_sessions
                   SET created_at=%s, last_activity_at=%s,
                       expires_at=%s, idle_expires_at=%s WHERE id=%s""",
                (NOW - timedelta(hours=2), NOW - timedelta(hours=2),
                 NOW - timedelta(seconds=1), NOW - timedelta(seconds=1), CHANNEL_SESSION),
            )
        elif mutation == "cross_tenant_binding":
            conn.execute(
                """INSERT INTO public.organization_memberships
                   (organization_id, user_id, role, status, created_by, approved_by, approved_at)
                   VALUES (%s, %s, 'field_agent', 'active', %s, %s, %s)
                   ON CONFLICT (organization_id, user_id) DO UPDATE SET status='active'""",
                (OTHER_ORG, REQUESTER, LEGACY_USER, LEGACY_USER, NOW),
            )
            other_binding = "30000000-0000-4000-8000-000000000001"
            conn.execute(
                """INSERT INTO public.channel_bindings
                   (id, organization_id, user_id, platform, bot_ref, actor_ref_hash,
                    status, activated_at, activated_by)
                   VALUES (%s, %s, %s, 'http_bot', 'approval-test-bot-other', %s,
                           'active', %s, %s)""",
                (other_binding, OTHER_ORG, REQUESTER, "c" * 64, NOW, REQUESTER),
            )
            conn.execute(
                "UPDATE public.gateway_execution_outbox SET channel_binding_id=%s WHERE id=%s",
                (other_binding, receipt.execution_ref),
            )
        elif mutation == "legacy_null_refs":
            conn.execute(
                "UPDATE public.gateway_execution_outbox SET channel_binding_id=NULL, channel_session_id=NULL WHERE id=%s",
                (receipt.execution_ref,),
            )

    worker = PostgresExecutionOutboxWorker(execution_worker_connection)
    authorizer = PostgresExecutionAuthorizationGuard(
        execution_authorizer_connection, record_access=lambda _job: True,
    )
    handler_calls = []
    outcome = worker.process_one(
        lambda job: (handler_calls.append(job) or ExecutionHandlerResult(
            succeeded=True, result_ref="must-not-be-created"
        )),
        authorize=authorizer, now=NOW,
    )
    assert outcome == "failed"
    assert handler_calls == []
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id=%s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("failed", "authorization_denied")


def test_request_approval_and_one_time_consumption_is_atomic(approval_service):
    service, repo, digest = approval_service
    requester = actor(REQUESTER, "field_agent")
    reviewer = actor(REVIEWER, "reviewer")

    pending = service.request(
        requester, "submit_for_verification", "case-100",
        "Submit case 100 for independent review",
    )
    assert pending.status == "pending"
    approved = service.approve(pending.approval_ref, reviewer)
    assert approved.status == "approved"
    assert approved.approver_ref == REVIEWER

    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-100", message_text="Submit case 100 for independent review",
    ) is True
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-100", message_text="Submit case 100 for independent review",
    ) is False

    with connect() as conn:
        row = conn.execute(
            """SELECT status, requester_user_id, approver_user_id, consumed_at
               FROM public.gateway_approval_requests WHERE id = %s""",
            (pending.approval_ref,),
        ).fetchone()
        events = conn.execute(
            """SELECT event_type FROM public.gateway_approval_events
               WHERE approval_id = %s ORDER BY occurred_at, id""",
            (pending.approval_ref,),
        ).fetchall()
    assert row[0] == "consumed"
    assert str(row[1]) == REQUESTER
    assert str(row[2]) == REVIEWER
    assert row[3] is not None
    assert len(events) == 3
    assert {item[0] for item in events} == {"requested", "approved", "consumed"}


def test_wrong_message_or_record_cannot_consume_approval(approval_service):
    service, _, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-101", "Submit exact payload A"
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-101", message_text="Submit altered payload B",
    ) is False
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-102", message_text="Submit exact payload A",
    ) is False


def test_self_approval_and_ineligible_approver_are_denied(approval_service):
    service, _, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-102", "Submit"
    )
    with pytest.raises(ApprovalError, match="requester cannot approve"):
        service.approve(pending.approval_ref, requester)
    with pytest.raises(ApprovalError, match="independent eligible approver"):
        service.approve(pending.approval_ref, actor(DONOR, "donor"))


def test_expired_approval_cannot_be_approved_or_consumed(approval_service):
    service, repo, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-103", "Submit"
    )
    # Move the test clock past the request's fixed expiry by using repository
    # methods with an explicit later timestamp.
    later = NOW + timedelta(minutes=11)
    expired = repo.approve_request(
        approval_ref=pending.approval_ref,
        approver=actor(REVIEWER, "reviewer"), now=later,
    )
    assert expired.status == "expired"
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-103", message_text="Submit",
    ) is False


def test_rejected_approval_is_terminal(approval_service):
    service, _, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-104", "Submit"
    )
    rejected = service.reject(pending.approval_ref, actor(REVIEWER, "reviewer"))
    assert rejected.status == "rejected"
    with pytest.raises(ApprovalError, match="no longer pending"):
        service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
        record_ref="case-104", message_text="Submit",
    ) is False


def test_cross_organization_approver_cannot_approve_request(approval_service):
    service, _, _ = approval_service
    pending = service.request(
        actor(REQUESTER, "field_agent"), "submit_for_verification",
        "case-105", "Submit",
    )
    with pytest.raises(ApprovalError, match="approval request unavailable"):
        service.approve(
            pending.approval_ref,
            actor(REVIEWER, "reviewer", organization=OTHER_ORG),
        )


def test_approval_role_and_membership_are_rechecked_at_decision_time(approval_service):
    service, _, _ = approval_service
    pending = service.request(
        actor(REQUESTER, "field_agent"), "submit_for_verification",
        "case-106", "Submit",
    )
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET role = 'donor'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REVIEWER),
        )
    with pytest.raises(ApprovalError, match="independent eligible approver"):
        service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))


def test_approval_role_has_narrow_privileges_and_browser_roles_have_none():
    with connect() as conn:
        assert conn.execute(
            "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'jusoor_approval_service'"
        ).fetchone() == (False, True)
        for browser_role in ("anon", "authenticated", "service_role"):
            assert conn.execute(
                "SELECT has_table_privilege(%s, 'public.gateway_approval_requests', 'SELECT')",
                (browser_role,),
            ).fetchone()[0] is False
            assert conn.execute(
                "SELECT has_table_privilege(%s, 'public.gateway_approval_events', 'INSERT')",
                (browser_role,),
            ).fetchone()[0] is False
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.gateway_approval_requests', 'intent_digest', 'SELECT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.organization_memberships', 'status', 'SELECT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.organization_memberships', 'created_by', 'SELECT')"
        ).fetchone()[0] is False
        assert conn.execute(
            "SELECT has_table_privilege('jusoor_approval_service', 'public.gateway_approval_events', 'UPDATE')"
        ).fetchone()[0] is False
        assert conn.execute(
            "SELECT has_table_privilege('jusoor_approval_service', 'public.gateway_approval_events', 'DELETE')"
        ).fetchone()[0] is False
        assert conn.execute(
            """SELECT c.relrowsecurity, c.relforcerowsecurity
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_approval_requests'"""
        ).fetchone() == (True, True)
        assert conn.execute(
            """SELECT c.relrowsecurity, c.relforcerowsecurity
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_approval_events'"""
        ).fetchone() == (True, True)
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.organization_memberships', 'status', 'UPDATE')"
        ).fetchone()[0] is False


def test_concurrent_consumers_can_consume_only_once(approval_service):
    service, _, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-race", "Submit race case"
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))

    def consume():
        return service.consume_approval(
            requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG, action="submit_for_verification",
            record_ref="case-race", message_text="Submit race case",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: consume(), range(2)))
    assert sorted(results) == [False, True]


def test_expiry_after_approval_prevents_consumption(approval_service):
    service, repo, digest = approval_service
    requester = actor(REQUESTER, "field_agent")
    message = "Submit but approval expires"
    pending = service.request(
        requester, "submit_for_verification", "case-expire-approved", message
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    later = NOW + timedelta(minutes=11)
    intent_digest = digest.digest(
        requester=requester, action="submit_for_verification",
        record_ref="case-expire-approved", message_text=message,
    )
    consumed = repo.consume_approval(
        requester=requester, action="submit_for_verification",
        record_ref="case-expire-approved", intent_digest=intent_digest,
        now=later,
    )
    assert consumed is False
    with connect() as conn:
        status = conn.execute(
            "SELECT status FROM public.gateway_approval_requests WHERE id = %s",
            (pending.approval_ref,),
        ).fetchone()[0]
    assert status == "expired"


def test_approved_request_is_revoked_if_approver_membership_changes(approval_service):
    service, _, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    pending = service.request(
        requester, "submit_for_verification", "case-revoked", "Submit revoke case"
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REVIEWER),
        )
    assert service.consume_approval(
        requester=gateway_actor(REQUESTER, "field_agent"), organization_ref=ORG,
        action="submit_for_verification", record_ref="case-revoked",
        message_text="Submit revoke case",
    ) is False
    with connect() as conn:
        row = conn.execute(
            "SELECT status FROM public.gateway_approval_requests WHERE id = %s",
            (pending.approval_ref,),
        ).fetchone()
        events = conn.execute(
            """SELECT event_type FROM public.gateway_approval_events
               WHERE approval_id = %s ORDER BY occurred_at, id""",
            (pending.approval_ref,),
        ).fetchall()
    assert row[0] == "revoked"
    assert len(events) == 3
    assert {event[0] for event in events} == {"requested", "approved", "revoked"}



def worker_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_execution_worker")
    return conn


def status_reader_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_execution_reader")
    return conn


def authorization_connection():
    conn = connect()
    conn.execute("SET ROLE jusoor_execution_authorizer")
    return conn


def enqueue_fixture_approval(service):
    requester = actor(REQUESTER, "field_agent")
    message = "Submit an approved synthetic case"
    pending = service.request(
        requester, "submit_for_verification", "case-outbox-01", message
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    principal = gateway_actor(REQUESTER, "field_agent")
    return pending, principal, message


def test_approval_consumption_and_outbox_insert_are_atomic_and_idempotent(approval_service):
    service, _, _ = approval_service
    pending, principal, message = enqueue_fixture_approval(service)

    first = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    second = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert first is not None and second is not None
    assert first.execution_ref == second.execution_ref
    assert first.idempotency_key == second.idempotency_key
    assert first.status == second.status == "queued"

    with connect() as conn:
        approval = conn.execute(
            "SELECT status FROM public.gateway_approval_requests WHERE id = %s",
            (pending.approval_ref,),
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT id, idempotency_key, status
               FROM public.gateway_execution_outbox WHERE approval_id = %s""",
            (pending.approval_ref,),
        ).fetchall()
        events = conn.execute(
            """SELECT event_type FROM public.gateway_approval_events
               WHERE approval_id = %s ORDER BY occurred_at, id""",
            (pending.approval_ref,),
        ).fetchall()
    assert approval == "consumed"
    assert len(rows) == 1
    assert str(rows[0][0]) == first.execution_ref
    assert rows[0][1] == first.idempotency_key
    assert rows[0][2] == "queued"
    assert [item[0] for item in events].count("consumed") == 1


def test_outbox_insert_failure_rolls_back_approval_consumption(approval_service):
    service, _, _ = approval_service
    pending, principal, message = enqueue_fixture_approval(service)
    with connect() as conn:
        conn.execute("""
            CREATE OR REPLACE FUNCTION public.test_reject_execution_outbox()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
              RAISE EXCEPTION 'synthetic outbox insert failure';
            END $$;
        """)
        conn.execute("""
            CREATE TRIGGER test_reject_execution_outbox
            BEFORE INSERT ON public.gateway_execution_outbox
            FOR EACH ROW EXECUTE FUNCTION public.test_reject_execution_outbox();
        """)
    try:
        with pytest.raises(psycopg.Error):
            service.enqueue_approved_execution(
                requester=principal, organization_ref=ORG,
                action="submit_for_verification", record_ref="case-outbox-01",
                message_text=message,
                channel_session=authorized_channel_session(),
    )
    finally:
        with connect() as conn:
            conn.execute("DROP TRIGGER IF EXISTS test_reject_execution_outbox ON public.gateway_execution_outbox")
            conn.execute("DROP FUNCTION IF EXISTS public.test_reject_execution_outbox()")
    with connect() as conn:
        status = conn.execute(
            "SELECT status FROM public.gateway_approval_requests WHERE id = %s",
            (pending.approval_ref,),
        ).fetchone()[0]
        count = conn.execute(
            "SELECT count(*) FROM public.gateway_execution_outbox WHERE approval_id = %s",
            (pending.approval_ref,),
        ).fetchone()[0]
    assert status == "approved"
    assert count == 0


def test_worker_claims_and_completes_once_and_rejects_stale_lease(approval_service):
    service, _, _ = approval_service
    pending, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=30)
    assert job is not None
    assert job.execution_ref == receipt.execution_ref
    assert job.idempotency_key == receipt.idempotency_key
    from dataclasses import replace
    assert worker.complete(
        replace(job, lease_token="00000000-0000-4000-8000-000000000099"),
        now=NOW + timedelta(seconds=1),
        result=ExecutionHandlerResult(succeeded=True, result_ref="synthetic-result-01"),
    ) is False
    assert worker.complete(
        job, now=NOW + timedelta(seconds=2),
        result=ExecutionHandlerResult(succeeded=True, result_ref="synthetic-result-01"),
    ) is True
    assert worker.complete(
        job, now=NOW + timedelta(seconds=3),
        result=ExecutionHandlerResult(succeeded=True, result_ref="synthetic-result-01"),
    ) is False
    with connect() as conn:
        row = conn.execute(
            "SELECT status, result_ref, attempt_count FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("succeeded", "synthetic-result-01", 1)

    # A lost HTTP response followed by a retry must return the persisted state,
    # not falsely report that an already completed execution is still queued.
    retried = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert retried is not None
    assert retried.execution_ref == receipt.execution_ref
    assert retried.idempotency_key == receipt.idempotency_key
    assert retried.status == "succeeded"


def test_expired_worker_lease_becomes_unknown_and_is_not_requeued(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=5)
    assert job is not None and job.execution_ref == receipt.execution_ref
    changed = worker.mark_expired_leases_unknown(now=NOW + timedelta(seconds=6))
    assert changed == 1
    assert worker.claim_next(now=NOW + timedelta(seconds=7)) is None
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("unknown", "lease_expired_outcome_unknown")


def test_ambiguous_handler_exception_is_recorded_unknown(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    result = worker.process_one(
        lambda _job: (_ for _ in ()).throw(TimeoutError("synthetic timeout")),
        authorize=lambda _job: True, now=NOW,
    )
    assert result == "unknown"
    with connect() as conn:
        row = conn.execute(
            """SELECT status, error_code FROM public.gateway_execution_outbox
               WHERE action = 'submit_for_verification'
                 AND record_ref = 'case-outbox-01'
               ORDER BY created_at DESC LIMIT 1"""
        ).fetchone()
    assert row == ("unknown", "handler_outcome_unknown")




def test_unknown_execution_reconciles_only_on_provider_confirmed_success(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=5)
    assert job is not None
    assert worker.mark_expired_leases_unknown(now=NOW + timedelta(seconds=6)) == 1

    unknown = worker.load_unknown(execution_ref=receipt.execution_ref)
    assert unknown is not None
    assert unknown.idempotency_key == receipt.idempotency_key
    assert worker.reconcile_unknown(
        unknown, now=NOW + timedelta(seconds=7),
        result=ExecutionReconciliationResult(
            outcome="confirmed_succeeded", result_ref="provider-effect-synthetic-01"
        ),
    ) is True
    assert worker.reconcile_unknown(
        unknown, now=NOW + timedelta(seconds=8),
        result=ExecutionReconciliationResult(
            outcome="confirmed_succeeded", result_ref="provider-effect-synthetic-01"
        ),
    ) is False
    with connect() as conn:
        row = conn.execute(
            "SELECT status, result_ref FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
        events = conn.execute(
            """SELECT event_type FROM public.gateway_execution_events
               WHERE execution_id = %s ORDER BY occurred_at, id""",
            (receipt.execution_ref,),
        ).fetchall()
    assert row == ("succeeded", "provider-effect-synthetic-01")
    assert {item[0] for item in events} == {"queued", "claimed", "unknown", "reconciled_succeeded"}
    assert len(events) == 4


def test_provider_not_found_leaves_unknown_and_never_requeues(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=5)
    assert job is not None
    assert worker.mark_expired_leases_unknown(now=NOW + timedelta(seconds=6)) == 1
    unknown = worker.load_unknown(execution_ref=receipt.execution_ref)
    assert unknown is not None
    assert worker.reconcile_unknown(
        unknown, now=NOW + timedelta(seconds=7),
        result=ExecutionReconciliationResult(outcome="not_found"),
    ) is False
    assert worker.claim_next(now=NOW + timedelta(seconds=8)) is None
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("unknown", "lease_expired_outcome_unknown")


def test_unknown_execution_reconciles_provider_confirmed_failure(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=5)
    assert job is not None
    assert worker.mark_expired_leases_unknown(now=NOW + timedelta(seconds=6)) == 1
    unknown = worker.load_unknown(execution_ref=receipt.execution_ref)
    assert unknown is not None
    assert worker.reconcile_unknown(
        unknown, now=NOW + timedelta(seconds=7),
        result=ExecutionReconciliationResult(
            outcome="confirmed_failed", error_code="provider_rejected"
        ),
    ) is True
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("failed", "provider_rejected")

def test_execution_status_repository_is_scoped_to_requester_and_organization(approval_service):
    service, _, _ = approval_service
    pending, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    repository = PostgresExecutionStatusRepository(status_reader_connection)
    own = repository.get_for_requester(
        execution_ref=receipt.execution_ref,
        organization_ref=ORG,
        requester_ref=REQUESTER,
    )
    assert own is not None
    assert own.execution_ref == receipt.execution_ref
    assert own.status == "queued"
    assert repository.get_for_requester(
        execution_ref=receipt.execution_ref,
        organization_ref=OTHER_ORG,
        requester_ref=REQUESTER,
    ) is None
    assert repository.get_for_requester(
        execution_ref=receipt.execution_ref,
        organization_ref=ORG,
        requester_ref=REVIEWER,
    ) is None


def test_concurrent_approval_enqueue_returns_one_stable_execution(approval_service):
    service, _, _ = approval_service
    pending, principal, message = enqueue_fixture_approval(service)

    def enqueue():
        return service.enqueue_approved_execution(
            requester=principal, organization_ref=ORG,
            action="submit_for_verification", record_ref="case-outbox-01",
            message_text=message,
            channel_session=authorized_channel_session(),
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda _n: enqueue(), range(2)))
    assert all(item is not None for item in receipts)
    assert receipts[0].execution_ref == receipts[1].execution_ref
    assert receipts[0].idempotency_key == receipts[1].idempotency_key
    with connect() as conn:
        count = conn.execute(
            "SELECT count(*) FROM public.gateway_execution_outbox WHERE approval_id = %s",
            (pending.approval_ref,),
        ).fetchone()[0]
    assert count == 1


def test_concurrent_workers_claim_distinct_outbox_rows(approval_service):
    service, _, _ = approval_service
    first, principal, message = enqueue_fixture_approval(service)
    first_receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    second_pending = service.request(
        actor(REQUESTER, "field_agent"), "submit_for_verification",
        "case-outbox-02", "Submit a second synthetic approved case",
    )
    service.approve(second_pending.approval_ref, actor(REVIEWER, "reviewer"))
    second_receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-02",
        message_text="Submit a second synthetic approved case",
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = list(pool.map(
            lambda _n: worker.claim_next(now=NOW, lease_seconds=30),
            range(2),
        ))
    assert all(job is not None for job in jobs)
    claimed = {job.execution_ref for job in jobs}
    assert claimed == {first_receipt.execution_ref, second_receipt.execution_ref}
    assert len(claimed) == 2


def test_definitive_worker_failure_is_terminal_and_audited(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW + timedelta(seconds=1), lease_seconds=30)
    assert job is not None and job.execution_ref == receipt.execution_ref
    assert worker.complete(
        job, now=NOW + timedelta(seconds=2),
        result=ExecutionHandlerResult(succeeded=False, error_code="policy_rejected"),
    ) is True
    assert worker.claim_next(now=NOW + timedelta(seconds=3)) is None
    with connect() as conn:
        status = conn.execute(
            "SELECT status FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()[0]
        events = conn.execute(
            """SELECT event_type FROM public.gateway_execution_events
               WHERE execution_id = %s ORDER BY occurred_at, id""",
            (receipt.execution_ref,),
        ).fetchall()
    assert status == "failed"
    assert [row[0] for row in events] == ["queued", "claimed", "failed"]


def test_new_identical_intent_uses_new_approved_request_not_old_consumed_receipt(approval_service):
    service, repository, _ = approval_service
    requester = actor(REQUESTER, "field_agent")
    principal = gateway_actor(REQUESTER, "field_agent")
    message = "Submit identical synthetic case"
    first = service.request(
        requester, "submit_for_verification", "case-identical", message
    )
    service.approve(first.approval_ref, actor(REVIEWER, "reviewer"))
    first_receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-identical",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    second = service.request(
        requester, "submit_for_verification", "case-identical", message
    )
    repository.approve_request(
        approval_ref=second.approval_ref,
        approver=actor(REVIEWER, "reviewer"),
        now=NOW + timedelta(seconds=1),
    )
    second_receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-identical",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert first_receipt is not None and second_receipt is not None
    assert first_receipt.execution_ref != second_receipt.execution_ref
    with connect() as conn:
        count = conn.execute(
            """SELECT count(*) FROM public.gateway_execution_outbox
               WHERE approval_id IN (%s, %s)""",
            (first.approval_ref, second.approval_ref),
        ).fetchone()[0]
    assert count == 2


def test_success_without_durable_result_reference_is_unknown_not_succeeded(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    result = worker.process_one(
        lambda _job: ExecutionHandlerResult(succeeded=True, result_ref=None),
        authorize=lambda _job: True, now=NOW,
    )
    assert result == "unknown"
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("unknown", "handler_outcome_unknown")



def test_execution_authorization_guard_rechecks_requester_and_approver_membership(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    job = worker.claim_next(now=NOW, lease_seconds=30)
    assert job is not None and job.execution_ref == receipt.execution_ref
    assert job.intent_digest and len(job.intent_digest) == 64
    guard = PostgresExecutionAuthorizationGuard(authorization_connection, record_access=lambda _job: True)
    assert guard(job) is True
    assert PostgresExecutionAuthorizationGuard(authorization_connection)(job) is False
    assert PostgresExecutionAuthorizationGuard(
        authorization_connection, record_access=lambda _job: False
    )(job) is False

    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REVIEWER),
        )
    assert guard(job) is False


def test_worker_does_not_call_handler_when_fresh_authorization_denies(approval_service):
    service, _, _ = approval_service
    _, principal, message = enqueue_fixture_approval(service)
    receipt = service.enqueue_approved_execution(
        requester=principal, organization_ref=ORG,
        action="submit_for_verification", record_ref="case-outbox-01",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    worker = PostgresExecutionOutboxWorker(worker_connection)
    calls = []
    result = worker.process_one(
        lambda job: calls.append(job),
        authorize=lambda _job: False,
        now=NOW,
    )
    assert result == "failed"
    assert calls == []
    with connect() as conn:
        row = conn.execute(
            "SELECT status, error_code FROM public.gateway_execution_outbox WHERE id = %s",
            (receipt.execution_ref,),
        ).fetchone()
    assert row == ("failed", "authorization_denied")


def _build_postgres_composed_api(service):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from jusoor_ai_engine.internal_api_app import create_jusoor_internal_api_app

    class SyntheticVerifier:
        def verify(self, token):
            subjects = {
                "field-token": REQUESTER,
                "reviewer-token": REVIEWER,
                "admin-token": "00000000-0000-4000-8000-000000000005",
                "other-org-token": REVIEWER,
            }
            subject = subjects.get(token)
            return SimpleNamespace(subject_ref=subject) if subject else None

    class PostgresMemberships:
        def list_for_subject(self, subject_ref):
            conn = connect()
            try:
                conn.execute("SET ROLE jusoor_identity_reader")
                rows = conn.execute(
                    """SELECT user_id, organization_id, role, status
                       FROM public.organization_memberships
                       WHERE user_id = %s ORDER BY organization_id""",
                    (subject_ref,),
                ).fetchall()
            finally:
                conn.close()
            return [
                SimpleNamespace(
                    subject_ref=str(row[0]),
                    organization_ref=str(row[1]),
                    role=row[2],
                    active=row[3] == "active",
                )
                for row in rows
            ]

    def status_connection():
        conn = connect()
        conn.execute("SET ROLE jusoor_execution_reader")
        return conn

    app = create_jusoor_internal_api_app(
        token_verifier=SyntheticVerifier(),
        memberships=PostgresMemberships(),
        approval_service=service,
        status_repository=PostgresExecutionStatusRepository(status_connection),
    )
    return TestClient(app)


def test_composed_api_creates_and_approves_request_using_postgres_memberships(approval_service):
    service, _, _ = approval_service
    client = _build_postgres_composed_api(service)
    payload = {
        "organization_ref": ORG,
        "action": "submit_for_verification",
        "record_ref": "api-synthetic-case",
        "message_text": "Synthetic API integration request",
    }

    created = client.post(
        "/internal/approvals", headers={"Authorization": "Bearer field-token"},
        json=payload,
    )
    assert created.status_code == 201
    assert created.json()["status"] == "pending"

    approved = client.post(
        f"/internal/approvals/{created.json()['approval_ref']}/approve",
        headers={"Authorization": "Bearer reviewer-token"},
        json={"organization_ref": ORG},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_composed_api_status_route_reads_postgres_only_for_requester(approval_service):
    service, _, _ = approval_service
    client = _build_postgres_composed_api(service)
    message = "Synthetic API execution status"
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "api-status-case",
        message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    receipt = service.enqueue_approved_execution(
        requester=gateway_actor(REQUESTER, "field_agent"),
        organization_ref=ORG,
        action="submit_for_verification",
        record_ref="api-status-case",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert receipt is not None and receipt.status == "queued"

    own = client.get(
        f"/internal/executions/{receipt.execution_ref}",
        params={"organization_ref": ORG},
        headers={"Authorization": "Bearer field-token"},
    )
    other = client.get(
        f"/internal/executions/{receipt.execution_ref}",
        params={"organization_ref": ORG},
        headers={"Authorization": "Bearer admin-token"},
    )

    assert own.status_code == 200
    assert own.json()["status"] == "queued"
    assert other.status_code == 404


def test_composed_api_rejects_invalid_token_and_cross_organization_status(approval_service):
    service, _, _ = approval_service
    client = _build_postgres_composed_api(service)
    message = "Synthetic API tenant boundary"
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "api-tenant-case",
        message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    receipt = service.enqueue_approved_execution(
        requester=gateway_actor(REQUESTER, "field_agent"),
        organization_ref=ORG,
        action="submit_for_verification",
        record_ref="api-tenant-case",
        message_text=message,
        channel_session=authorized_channel_session(),
    )
    assert receipt is not None

    forged = client.get(
        f"/internal/executions/{receipt.execution_ref}",
        params={"organization_ref": ORG},
        headers={"Authorization": "Bearer forged"},
    )
    cross_org = client.get(
        f"/internal/executions/{receipt.execution_ref}",
        params={"organization_ref": OTHER_ORG},
        headers={"Authorization": "Bearer other-org-token"},
    )

    assert forged.status_code == 401
    assert cross_org.status_code == 404


def test_composed_api_rechecks_membership_after_suspension(approval_service):
    service, _, _ = approval_service
    client = _build_postgres_composed_api(service)
    payload = {
        "organization_ref": ORG,
        "action": "submit_for_verification",
        "record_ref": "api-membership-revocation",
        "message_text": "Synthetic membership revocation test",
    }

    # Request succeeds while the requester membership is active.
    created = client.post(
        "/internal/approvals",
        headers={"Authorization": "Bearer field-token"},
        json=payload,
    )
    assert created.status_code == 201

    # A later decision must re-check the requester and approver in PostgreSQL.
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REQUESTER),
        )
    denied = client.post(
        f"/internal/approvals/{created.json()['approval_ref']}/approve",
        headers={"Authorization": "Bearer reviewer-token"},
        json={"organization_ref": ORG},
    )
    assert denied.status_code == 404

    # Restore only this synthetic fixture row, approve and enqueue a second request.
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'active'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REQUESTER),
        )
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "api-status-revocation",
        "Synthetic status membership revocation",
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))
    receipt = service.enqueue_approved_execution(
        requester=gateway_actor(REQUESTER, "field_agent"),
        organization_ref=ORG,
        action="submit_for_verification",
        record_ref="api-status-revocation",
        message_text="Synthetic status membership revocation",
        channel_session=authorized_channel_session(),
    )
    assert receipt is not None

    # The status endpoint must not disclose even the requester's own old status
    # after their organization membership has been suspended.
    with connect() as conn:
        conn.execute(
            """UPDATE public.organization_memberships SET status = 'suspended'
               WHERE organization_id = %s AND user_id = %s""",
            (ORG, REQUESTER),
        )
    status = client.get(
        f"/internal/executions/{receipt.execution_ref}",
        params={"organization_ref": ORG},
        headers={"Authorization": "Bearer field-token"},
    )
    assert status.status_code == 404


def test_postgres_gateway_ingress_to_approved_worker_is_composed_end_to_end(
    approval_service,
):
    """Exercise web JWT adapter, durable session, approval, outbox and worker.

    PostgreSQL roles and repositories are real; JWT verification, record access,
    classification, and the final handler are synthetic test doubles. No network
    provider, Telegram, ByteChef, or beneficiary data is involved.
    """
    service, _, _ = approval_service
    bot_ref = "synthetic-web-" + uuid4().hex[:12]
    jwt_session_ref = str(uuid4())
    actor_hasher = HmacActorHasher(b"synthetic-actor-hmac-key-material-32")
    session_hasher = HmacUpstreamSessionHasher(
        b"synthetic-session-hmac-key-material-32"
    )
    actor_hash = actor_hasher.digest("web", bot_ref, REQUESTER)

    with connect() as conn:
        conn.execute(
            """INSERT INTO public.channel_bindings
               (organization_id, user_id, platform, bot_ref, actor_ref_hash,
                status, activated_at, activated_by)
               VALUES (%s, %s, 'web', %s, %s, 'active', %s, %s)""",
            (ORG, REQUESTER, bot_ref, actor_hash, NOW, LEGACY_USER),
        )

    class SyntheticJwtVerifier:
        def verify(self, token):
            if token != "synthetic-supabase-access-token":
                raise ValueError("invalid synthetic token")
            return {
                "sub": REQUESTER,
                "session_id": jwt_session_ref,
                "role": "authenticated",
                "aud": "authenticated",
                "iss": "https://synthetic.supabase.co/auth/v1",
            }

    def channel_session_connection():
        conn = connect()
        conn.execute("SET ROLE jusoor_channel_session")
        return conn

    session_repository = PostgresChannelSessionRepository(
        channel_session_connection,
        absolute_ttl=timedelta(hours=1),
        idle_ttl=timedelta(minutes=20),
        clock=lambda: NOW,
    )
    trusted_identity = PostgresTrustedIdentityResolver(
        connection_factory=connect,
        session_repository=session_repository,
    )

    memberships = PostgresIdentityRepository(
        lambda: _role_connection_for_test("jusoor_identity_reader")
    )

    class PrincipalResolver:
        def __init__(self):
            self.error = None

        def resolve_for_session(self, session):
            try:
                rows = memberships.list_for_subject(session.subject_ref)
                found = [
                    item for item in rows
                    if item.organization_ref == session.organization_ref and item.active
                ]
                all_active = [item for item in rows if item.active]
                if len(found) != 1 or len(all_active) != 1:
                    raise ValueError(
                        "exactly one active organization membership required"
                    )
                return gateway_actor(
                    session.subject_ref, found[0].role, session.organization_ref
                )
            except Exception as exc:
                self.error = f"{type(exc).__name__}: {exc}"
                raise

    class RecordAccess:
        def verify_access(self, principal, action, record_ref):
            return (
                principal.subject_ref == REQUESTER
                and action == "submit_for_verification"
                and record_ref == "synthetic-case-e2e"
            )

    class Classifier:
        def classify_request(self, _principal, _action, _record_ref):
            return "deidentified"

    class NoExternalDispatch:
        def __init__(self):
            self.calls = []

        def dispatch(self, **kwargs):
            self.calls.append(kwargs)
            raise AssertionError("approval-gated action must never dispatch inline")

    dispatcher = NoExternalDispatch()
    principal_resolver = PrincipalResolver()
    gateway = GatewayExecutionService(
        principal_resolver=principal_resolver,
        record_access=RecordAccess(),
        data_classification=Classifier(),
        approvals=service,
        dispatcher=dispatcher,
    )
    runtime = GatewayRuntimeDependencies(
        verifier=SyntheticJwtVerifier(),
        resolver=trusted_identity,
        actor_hasher=actor_hasher,
        session_hasher=session_hasher,
        bot_ref=bot_ref,
        execution_service=gateway,
    )
    app = FastAPI()
    mount_gateway_runtime(app, runtime)

    message = "Submit synthetic end-to-end case for reviewer"
    pending = service.request(
        actor(REQUESTER, "field_agent"),
        "submit_for_verification",
        "synthetic-case-e2e",
        message,
    )
    service.approve(pending.approval_ref, actor(REVIEWER, "reviewer"))

    response = TestClient(app).post(
        "/internal/gateway/execute",
        headers={"Authorization": "Bearer synthetic-supabase-access-token"},
        json={
            "intent": {
                "organization_ref": ORG,
                "action": "submit_for_verification",
                "record_ref": "synthetic-case-e2e",
            },
            "message_text": message,
        },
    )
    assert response.status_code == 200, response.text
    assert principal_resolver.error is None, principal_resolver.error
    body = response.json()
    assert body["reason"] == "queued_for_execution"
    assert body["execution_status"] == "queued"
    assert body["executed"] is False
    assert body["requires_human_approval"] is True
    assert dispatcher.calls == []

    with connect() as conn:
        queued = conn.execute(
            """SELECT channel_binding_id::text, channel_session_id::text, status
               FROM public.gateway_execution_outbox WHERE approval_id = %s""",
            (pending.approval_ref,),
        ).fetchone()
        assert queued is not None
        assert queued[0] is not None and queued[1] is not None
        assert queued[2] == "queued"
        session_row = conn.execute(
            "SELECT status FROM public.channel_sessions WHERE id = %s",
            (queued[1],),
        ).fetchone()
        assert session_row == ("active",)

    authorizer = PostgresExecutionAuthorizationGuard(
        execution_authorizer_connection,
        record_access=lambda _job: True,
    )
    worker = PostgresExecutionOutboxWorker(execution_worker_connection)
    handler_calls = []

    def synthetic_handler(job):
        handler_calls.append(job)
        assert job.channel_binding_ref == queued[0]
        assert job.channel_session_ref == queued[1]
        return ExecutionHandlerResult(
            succeeded=True, result_ref="synthetic-e2e-result"
        )

    outcome = worker.process_one(
        synthetic_handler, authorize=authorizer, now=NOW
    )
    assert outcome == "succeeded"
    assert len(handler_calls) == 1
    assert dispatcher.calls == []


def _role_connection_for_test(role: str):
    conn = connect()
    conn.execute(f"SET ROLE {role}")
    return conn
