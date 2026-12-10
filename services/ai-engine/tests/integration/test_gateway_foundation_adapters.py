"""Adapter integration against the tracked gateway foundation migration.

Runs only on an ephemeral PostgreSQL CI service. All identities and records
are synthetic; repository connections SET ROLE to the exact NOLOGIN roles.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
import pytest

from jusoor_ai_engine.approval_workflow import ApprovalActor, HumanApprovalService
from jusoor_ai_engine.execution_authorization import PostgresExecutionAuthorizationGuard
from jusoor_ai_engine.execution_outbox import (
    ExecutionHandlerResult,
    PostgresExecutionOutboxWorker,
)
from jusoor_ai_engine.execution_status_repository import PostgresExecutionStatusRepository
from jusoor_ai_engine.identity_lifecycle import (
    HmacActorHasher,
    IdentityLifecycleService,
    LifecycleAuditEvent,
)
from jusoor_ai_engine.identity_resolver import VerifiedIdentity
from jusoor_ai_engine.postgres_approval_repository import (
    HmacApprovalDigest,
    PostgresApprovalRepository,
)
from jusoor_ai_engine.postgres_identity_lifecycle_repository import (
    PostgresIdentityLifecycleRepository,
)
from jusoor_ai_engine.postgres_identity_repository import PostgresIdentityRepository

pytestmark = pytest.mark.skipif(
    not os.getenv("JUSOOR_TEST_DSN"),
    reason="requires isolated PostgreSQL CI service",
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def connect():
    return psycopg.connect(os.environ["JUSOOR_TEST_DSN"])


def role_connection(role: str):
    def factory():
        conn = connect()
        conn.execute(f"SET ROLE {role}")
        return conn
    return factory


def seed_identity_fixture():
    org, admin, member, requester, reviewer, target = [str(uuid4()) for _ in range(6)]
    with connect() as conn:
        conn.execute(
            "INSERT INTO auth.users(id) VALUES (%s),(%s),(%s),(%s),(%s) ON CONFLICT DO NOTHING",
            (admin, member, requester, reviewer, target),
        )
        conn.execute(
            "INSERT INTO public.organizations(id,name) VALUES (%s,%s)",
            (org, "Synthetic CI organization"),
        )
        conn.execute(
            """INSERT INTO public.organization_memberships
               (organization_id,user_id,role,status,created_by,approved_by,approved_at)
               VALUES (%s,%s,'system_admin','active',%s,%s,%s),
                      (%s,%s,'field_agent','active',%s,%s,%s),
                      (%s,%s,'field_agent','active',%s,%s,%s),
                      (%s,%s,'reviewer','active',%s,%s,%s)""",
            (org, admin, admin, admin, NOW,
             org, member, admin, admin, NOW,
             org, requester, admin, admin, NOW,
             org, reviewer, admin, admin, NOW),
        )
    return org, admin, member, requester, reviewer, target


class ProofVerifier:
    def verify(self, platform, bot_ref, actor_ref, proof_token):
        return (
            platform == "telegram"
            and bot_ref == "synthetic-ci-bot"
            and actor_ref == "synthetic-actor"
            and proof_token == "synthetic-proof"
        )


def test_real_migration_roles_drive_identity_approval_and_execution():
    org, admin, member, requester, reviewer, target = seed_identity_fixture()

    # Identity writer: invite/activate member and create/revoke a channel link.
    writer = PostgresIdentityLifecycleRepository(
        role_connection("jusoor_identity_writer")
    )
    lifecycle = IdentityLifecycleService(
        writer,
        HmacActorHasher(b"synthetic-actor-hmac-key-material-32"),
        ProofVerifier(),
        clock=lambda: NOW,
    )
    admin_identity = VerifiedIdentity(
        subject_ref=admin, organization_ref=org, role="system_admin"
    )
    member_identity = VerifiedIdentity(
        subject_ref=member, organization_ref=org, role="field_agent"
    )
    invited = lifecycle.invite_member(admin_identity, org, target, "field_agent")
    assert invited.status == "invited"
    active = lifecycle.approve_membership(admin_identity, invited.membership_ref)
    assert active.status == "active"

    pending_link = lifecycle.request_channel_binding(
        member_identity, "telegram", "synthetic-ci-bot", "synthetic-actor"
    )
    assert pending_link.status == "pending"
    active_link = lifecycle.confirm_channel_binding(
        member_identity, pending_link.binding_ref,
        "synthetic-actor", "synthetic-proof",
    )
    assert active_link.status == "active"
    revoked_link = lifecycle.revoke_channel_binding(
        member_identity, pending_link.binding_ref
    )
    assert revoked_link.status == "revoked"

    # Identity reader: only read methods work under its dedicated role.
    reader = PostgresIdentityRepository(
        role_connection("jusoor_identity_reader")
    )
    assert any(
        item.subject_ref == target
        for item in reader.list_for_subject(target)
    )
    listed_links = reader.list_bindings_for_organization(org, member)
    assert len(listed_links) == 1 and listed_links[0].status == "revoked"

    # Approval service: request, independent approval, atomic consume + outbox.
    approval_repo = PostgresApprovalRepository(
        role_connection("jusoor_approval_service")
    )
    digest = HmacApprovalDigest(b"synthetic-approval-hmac-key-material-32")
    requester_actor = ApprovalActor(
        subject_ref=requester, organization_ref=org,
        role="field_agent", membership_active=True,
    )
    reviewer_actor = ApprovalActor(
        subject_ref=reviewer, organization_ref=org,
        role="reviewer", membership_active=True,
    )
    service = HumanApprovalService(
        approval_repo, digest, clock=lambda: NOW
    )
    message = "Synthetic CI approval intent"
    pending = service.request(
        requester_actor, "submit_for_verification", "synthetic-case-001", message
    )
    approved = service.approve(pending.approval_ref, reviewer_actor)
    assert approved.status == "approved"

    intent_digest = digest.digest(
        requester=requester_actor,
        action="submit_for_verification",
        record_ref="synthetic-case-001",
        message_text=message,
    )
    receipt = approval_repo.enqueue_approved_execution(
        requester=requester_actor,
        action="submit_for_verification",
        record_ref="synthetic-case-001",
        intent_digest=intent_digest,
        now=NOW,
    )
    assert receipt is not None and receipt.status == "queued"
    # A lost-response retry returns the same durable receipt, never a second job.
    retry = approval_repo.enqueue_approved_execution(
        requester=requester_actor,
        action="submit_for_verification",
        record_ref="synthetic-case-001",
        intent_digest=intent_digest,
        now=NOW,
    )
    assert retry == receipt

    # Execution authorizer + worker + status reader each use separate roles.
    authorizer = PostgresExecutionAuthorizationGuard(
        role_connection("jusoor_execution_authorizer"),
        record_access=lambda job: True,
    )
    worker = PostgresExecutionOutboxWorker(
        role_connection("jusoor_execution_worker")
    )
    status_reader = PostgresExecutionStatusRepository(
        role_connection("jusoor_execution_reader")
    )

    outcome = worker.process_one(
        lambda job: ExecutionHandlerResult(
            succeeded=True, result_ref="synthetic-result-001"
        ),
        authorize=authorizer,
        now=NOW,
    )
    assert outcome == "succeeded"

    status = status_reader.get_for_requester(
        execution_ref=receipt.execution_ref,
        organization_ref=org,
        requester_ref=requester,
    )
    assert status is not None and status.status == "succeeded"
    assert status_reader.get_for_requester(
        execution_ref=receipt.execution_ref,
        organization_ref=org,
        requester_ref=reviewer,
    ) is None


def test_identity_write_and_audit_are_one_transaction():
    org, admin, _member, _requester, _reviewer, target = seed_identity_fixture()
    writer = PostgresIdentityLifecycleRepository(
        role_connection("jusoor_identity_writer")
    )
    rollback_subject = str(uuid4())
    with connect() as conn:
        conn.execute("INSERT INTO auth.users(id) VALUES (%s)", (rollback_subject,))
    event = LifecycleAuditEvent(
        event_ref=f"evt-{uuid4()}",
        action="membership_invited",
        organization_ref=org,
        actor_ref=str(uuid4()),  # valid UUID, deliberately absent from auth.users
        target_ref=target,
        resource_ref="synthetic-rollback",
        occurred_at=NOW,
    )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        writer.create_invited_membership(
            org, rollback_subject, "field_agent", admin, event
        )
    with connect() as conn:
        count = conn.execute(
            """SELECT count(*) FROM public.organization_memberships
               WHERE organization_id=%s AND created_by=%s
                 AND status='invited'""",
            (org, admin),
        ).fetchone()[0]
    assert count == 0


def test_backend_roles_cannot_escalate_or_rewrite_audit():
    with connect() as conn:
        assert not conn.execute(
            "SELECT has_column_privilege('jusoor_identity_writer',"
            "'public.organization_memberships','role','UPDATE')"
        ).fetchone()[0]
        assert not conn.execute(
            "SELECT has_table_privilege('jusoor_identity_writer',"
            "'public.identity_lifecycle_audit','UPDATE')"
        ).fetchone()[0]
        assert not conn.execute(
            "SELECT has_table_privilege('jusoor_identity_writer',"
            "'public.identity_lifecycle_audit','DELETE')"
        ).fetchone()[0]
        assert not conn.execute(
            "SELECT has_table_privilege('jusoor_execution_reader',"
            "'public.gateway_execution_outbox','UPDATE')"
        ).fetchone()[0]
        assert not conn.execute(
            "SELECT has_table_privilege('jusoor_execution_worker',"
            "'public.gateway_execution_outbox','DELETE')"
        ).fetchone()[0]


def test_server_runtime_composes_without_connecting_or_mounting_routes():
    from jusoor_ai_engine.server_runtime import (
        ROLE_BY_FACTORY,
        build_jusoor_server_runtime,
    )

    def make_unopened_factory():
        def unopened():
            raise AssertionError("composition must not open a database connection")
        return unopened

    factories = {key: make_unopened_factory() for key in ROLE_BY_FACTORY}
    runtime = build_jusoor_server_runtime(
        issuer="https://synthetic.supabase.co/auth/v1",
        fetch_jwks=lambda _issuer: {"keys": []},
        connection_factories=factories,
        actor_hash_secret=b"a" * 32,
        approval_digest_secret=b"b" * 32,
        channel_proof_verifier=ProofVerifier(),
        record_access=lambda _job: True,
        clock=lambda: NOW,
    )

    # Composition alone creates no DB connection, server, or ASGI routes.
    assert runtime.identity is not None
    assert runtime.lifecycle is not None
    assert runtime.approvals is not None
    assert runtime.execution_worker is not None

    # The host must explicitly request the internal app; it contains no public,
    # channel-ingress, or documentation routes.
    app = runtime.create_internal_api_app()
    # FastAPI may retain included routers as deferred router objects in
    # app.routes; the generated schema resolves their effective API paths.
    paths = set(app.openapi()["paths"])
    assert "/internal/approvals" in paths
    assert "/internal/approvals/{approval_ref}/approve" in paths
    assert "/internal/executions/{execution_ref}" in paths
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_server_runtime_rejects_reused_capability_factory():
    from jusoor_ai_engine.server_runtime import (
        ROLE_BY_FACTORY,
        build_jusoor_server_runtime,
    )

    def unopened():
        raise AssertionError("factory must not be called")

    factories = {key: unopened for key in ROLE_BY_FACTORY}
    with pytest.raises(ValueError, match="distinct"):
        build_jusoor_server_runtime(
            issuer="https://synthetic.supabase.co/auth/v1",
            fetch_jwks=lambda _issuer: {"keys": []},
            connection_factories=factories,
            actor_hash_secret=b"a" * 32,
            approval_digest_secret=b"b" * 32,
            channel_proof_verifier=ProofVerifier(),
            record_access=lambda _job: True,
            clock=lambda: NOW,
        )


def test_role_bound_connection_factory_checks_effective_postgres_role():
    from jusoor_ai_engine.server_runtime import RoleBoundConnectionFactory

    class Cursor:
        def __init__(self, role):
            self.role = role

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, _query):
            return None

        def fetchone(self):
            return (self.role,)

    class Connection:
        def __init__(self, role):
            self.role = role
            self.closed = False

        def cursor(self):
            return Cursor(self.role)

        def close(self):
            self.closed = True

    accepted = Connection("jusoor_identity_reader")
    factory = RoleBoundConnectionFactory(
        lambda: accepted, "jusoor_identity_reader"
    )
    assert factory() is accepted

    rejected = Connection("postgres")
    factory = RoleBoundConnectionFactory(
        lambda: rejected, "jusoor_identity_reader"
    )
    with pytest.raises(RuntimeError, match="role mismatch"):
        factory()
    assert rejected.closed is True


def test_server_runtime_respects_jwks_provider_cache_limit():
    from jusoor_ai_engine.server_runtime import (
        ROLE_BY_FACTORY,
        build_jusoor_server_runtime,
    )

    def make_unopened_factory():
        def unopened():
            raise AssertionError("factory must not be called")
        return unopened

    with pytest.raises(ValueError, match="30 and 600"):
        build_jusoor_server_runtime(
            issuer="https://synthetic.supabase.co/auth/v1",
            fetch_jwks=lambda _issuer: {"keys": []},
            connection_factories={
                key: make_unopened_factory() for key in ROLE_BY_FACTORY
            },
            actor_hash_secret=b"a" * 32,
            approval_digest_secret=b"b" * 32,
            channel_proof_verifier=ProofVerifier(),
            record_access=lambda _job: True,
            clock=lambda: NOW,
            jwks_cache_ttl_seconds=601,
        )


def test_runtime_outbox_entrypoint_always_uses_fresh_authorization_guard(monkeypatch):
    from jusoor_ai_engine.server_runtime import (
        ROLE_BY_FACTORY,
        build_jusoor_server_runtime,
    )

    def make_unopened_factory():
        def unopened():
            raise AssertionError("factory must not be called")
        return unopened

    runtime = build_jusoor_server_runtime(
        issuer="https://synthetic.supabase.co/auth/v1",
        fetch_jwks=lambda _issuer: {"keys": []},
        connection_factories={
            key: make_unopened_factory() for key in ROLE_BY_FACTORY
        },
        actor_hash_secret=b"a" * 32,
        approval_digest_secret=b"b" * 32,
        channel_proof_verifier=ProofVerifier(),
        record_access=lambda _job: True,
        clock=lambda: NOW,
    )
    captured = {}

    def fake_process_one(handler, **kwargs):
        captured.update(kwargs)
        return "empty"

    monkeypatch.setattr(runtime.execution_worker, "process_one", fake_process_one)
    assert runtime.process_one_authorized(lambda _job: None, now=NOW) == "empty"
    assert captured["authorize"] is runtime.execution_authorizer
    assert captured["now"] == NOW
    assert captured["lease_seconds"] == 60
