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
        for role in ("jusoor_approval_service", "jusoor_execution_worker"):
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


def test_approval_adapter_can_enqueue_but_cannot_dispatch_or_update_outbox():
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
        ).fetchone()[0] is False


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


def test_outbox_rejects_invalid_state_and_lease_combinations():
    with connect() as conn:
        with pytest.raises(psycopg.errors.CheckViolation):
            with conn.transaction():
                conn.execute(
                    """INSERT INTO public.gateway_execution_outbox
                       (approval_id, organization_id, requester_user_id, action,
                        intent_digest, idempotency_key, status)
                       VALUES (
                         '20000000-0000-4000-8000-000000000001',
                         '10000000-0000-4000-8000-000000000001',
                         '00000000-0000-4000-8000-000000000001',
                         'submit_for_verification', repeat('a', 64),
                         'approval:invalid-state', 'processing')"""
                )
