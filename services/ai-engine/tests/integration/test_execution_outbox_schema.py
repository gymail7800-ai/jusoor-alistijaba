"""Schema and privilege checks for the durable execution outbox draft."""
from __future__ import annotations

import os
import pytest
import psycopg

pytestmark = pytest.mark.skipif(
    not os.getenv("JUSOOR_TEST_DSN"),
    reason="requires isolated PostgreSQL CI service",
)


def connect():
    return psycopg.connect(os.environ["JUSOOR_TEST_DSN"])


def test_execution_outbox_is_forced_rls_and_roles_are_server_only():
    with connect() as conn:
        for table in ("gateway_execution_outbox", "gateway_execution_events"):
            flags = conn.execute(
                """SELECT c.relrowsecurity, c.relforcerowsecurity
                   FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = %s""",
                (table,),
            ).fetchone()
            assert flags == (True, True)
        for role in ("jusoor_approval_service", "jusoor_execution_worker", "jusoor_execution_reader", "jusoor_execution_authorizer"):
            assert conn.execute(
                "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = %s",
                (role,),
            ).fetchone() == (False, True)
        for browser_role in ("anon", "authenticated", "service_role"):
            for table in ("gateway_execution_outbox", "gateway_execution_events"):
                assert conn.execute(
                    "SELECT has_table_privilege(%s, %s, 'SELECT')",
                    (browser_role, f"public.{table}"),
                ).fetchone()[0] is False
                assert conn.execute(
                    "SELECT has_table_privilege(%s, %s, 'INSERT')",
                    (browser_role, f"public.{table}"),
                ).fetchone()[0] is False


def test_approval_adapter_can_enqueue_metadata_but_cannot_update_status():
    with connect() as conn:
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_approval_service', 'public.gateway_execution_outbox',
                 'approval_id', 'INSERT')"""
        ).fetchone()[0] is True
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_approval_service', 'public.gateway_execution_outbox',
                 'status', 'UPDATE')"""
        ).fetchone()[0] is False
        assert conn.execute(
            """SELECT has_table_privilege(
                 'jusoor_approval_service', 'public.gateway_execution_events',
                 'INSERT')"""
        ).fetchone()[0] is True


def test_worker_has_only_outbox_lifecycle_updates_and_append_only_events():
    with connect() as conn:
        for column in ("status", "lease_token", "attempt_count", "finished_at"):
            assert conn.execute(
                """SELECT has_column_privilege(
                     'jusoor_execution_worker', 'public.gateway_execution_outbox',
                     %s, 'UPDATE')""",
                (column,),
            ).fetchone()[0] is True
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_execution_worker', 'public.gateway_execution_outbox',
                 'intent_digest', 'UPDATE')"""
        ).fetchone()[0] is False
        assert conn.execute(
            """SELECT has_table_privilege(
                 'jusoor_execution_worker', 'public.gateway_execution_events',
                 'UPDATE')"""
        ).fetchone()[0] is False
        assert conn.execute(
            """SELECT has_table_privilege(
                 'jusoor_execution_worker', 'public.gateway_execution_events',
                 'DELETE')"""
        ).fetchone()[0] is False


def test_outbox_declares_unique_approval_and_strict_lease_state_constraints():
    with connect() as conn:
        constraints = conn.execute(
            """SELECT conname, pg_get_constraintdef(oid)
               FROM pg_constraint
               WHERE conrelid = 'public.gateway_execution_outbox'::regclass"""
        ).fetchall()
    definitions = {name: definition for name, definition in constraints}
    assert any(
        "approval_id" in definition and "UNIQUE" in definition.upper()
        for definition in definitions.values()
    )
    lease_checks = [
        definition for definition in definitions.values()
        if "lease_token" in definition and "processing" in definition
    ]
    assert lease_checks
    assert "gateway_execution_outbox_approval_id_key" in definitions
    assert "gateway_execution_outbox_idempotency_key_key" in definitions




def test_execution_outbox_channel_refs_and_authorizer_privileges_are_present():
    with connect() as conn:
        columns = {
            row[0] for row in conn.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema='public' AND table_name='gateway_execution_outbox'"""
            ).fetchall()
        }
        assert {"channel_binding_id", "channel_session_id"}.issubset(columns)
        for table, column in (
            ("public.channel_bindings", "status"),
            ("public.channel_bindings", "organization_id"),
            ("public.channel_bindings", "user_id"),
            ("public.channel_sessions", "status"),
            ("public.channel_sessions", "binding_id"),
            ("public.channel_sessions", "expires_at"),
            ("public.channel_sessions", "idle_expires_at"),
        ):
            assert conn.execute(
                "SELECT has_column_privilege('jusoor_execution_authorizer', %s, %s, 'SELECT')",
                (table, column),
            ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_execution_worker', 'public.gateway_execution_outbox', 'channel_session_id', 'SELECT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.gateway_execution_outbox', 'channel_binding_id', 'INSERT')"
        ).fetchone()[0] is True
        assert conn.execute(
            "SELECT has_column_privilege('jusoor_approval_service', 'public.gateway_execution_outbox', 'channel_session_id', 'SELECT')"
        ).fetchone()[0] is True


def test_execution_status_reader_is_read_only_and_sees_only_minimal_columns():
    with connect() as conn:
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_execution_reader', 'public.gateway_execution_outbox',
                 'id', 'SELECT')"""
        ).fetchone()[0] is True
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_execution_reader', 'public.gateway_execution_outbox',
                 'status', 'SELECT')"""
        ).fetchone()[0] is True
        for column in ("action", "record_ref", "intent_digest", "idempotency_key"):
            assert conn.execute(
                """SELECT has_column_privilege(
                     'jusoor_execution_reader', 'public.gateway_execution_outbox',
                     %s, 'SELECT')""",
                (column,),
            ).fetchone()[0] is False
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            assert conn.execute(
                "SELECT has_table_privilege('jusoor_execution_reader', 'public.gateway_execution_outbox', %s)",
                (privilege,),
            ).fetchone()[0] is False



def test_execution_authorizer_is_read_only_and_cannot_access_outbox_payload():
    with connect() as conn:
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_execution_authorizer', 'public.organization_memberships',
                 'role', 'SELECT')"""
        ).fetchone()[0] is True
        assert conn.execute(
            """SELECT has_column_privilege(
                 'jusoor_execution_authorizer', 'public.gateway_approval_requests',
                 'intent_digest', 'SELECT')"""
        ).fetchone()[0] is True
        for table in ("public.gateway_approval_requests", "public.organization_memberships"):
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                assert conn.execute(
                    "SELECT has_table_privilege('jusoor_execution_authorizer', %s, %s)",
                    (table, privilege),
                ).fetchone()[0] is False
        assert conn.execute(
            """SELECT has_table_privilege(
                 'jusoor_execution_authorizer', 'public.gateway_execution_outbox',
                 'SELECT')"""
        ).fetchone()[0] is False
