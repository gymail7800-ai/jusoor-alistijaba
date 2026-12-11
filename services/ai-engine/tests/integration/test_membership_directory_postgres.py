"""Ephemeral PostgreSQL integration checks for the membership reader.

Skipped outside CI unless synthetic test DSNs are supplied. Never connects to
the user's Supabase project.
"""
from __future__ import annotations

import os
import psycopg
import pytest

from jusoor_ai_engine.humanitarian_governance import Role
from jusoor_ai_engine.membership_directory import ReadOnlyMembershipDirectory
from jusoor_ai_engine.server_authorization import Membership

USER_ONE = "00000000-0000-4000-8000-000000000001"
USER_TWO = "00000000-0000-4000-8000-000000000002"
ORG_ONE = "10000000-0000-4000-8000-000000000001"
ORG_TWO = "10000000-0000-4000-8000-000000000002"


@pytest.fixture(scope="module")
def postgres_membership_reader():
    admin_dsn = os.getenv("JUSOOR_TEST_ADMIN_DSN")
    reader_dsn = os.getenv("JUSOOR_TEST_READER_DSN")
    if not admin_dsn or not reader_dsn:
        pytest.skip("ephemeral PostgreSQL DSNs are not configured")

    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        with admin.cursor() as cur:
            cur.execute("CREATE ROLE jusoor_membership_reader NOLOGIN NOBYPASSRLS")
            cur.execute(
                "CREATE ROLE jusoor_membership_test_login LOGIN INHERIT NOBYPASSRLS "
                "PASSWORD 'ephemeral-ci-only'"
            )
            cur.execute("GRANT jusoor_membership_reader TO jusoor_membership_test_login")
            cur.execute("CREATE SCHEMA auth")
            cur.execute("""
                CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE
                AS $function$
                    SELECT nullif(current_setting('request.jwt.claim.sub', true), '')::uuid
                $function$
            """)
            cur.execute("GRANT USAGE ON SCHEMA auth TO jusoor_membership_reader")
            cur.execute("GRANT EXECUTE ON FUNCTION auth.uid() TO jusoor_membership_reader")
            cur.execute("""
                CREATE TABLE public.organization_memberships (
                    organization_id uuid NOT NULL,
                    user_id uuid NOT NULL,
                    role text NOT NULL,
                    status text NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE public.channel_bindings (
                    id integer PRIMARY KEY,
                    opaque_value text NOT NULL
                )
            """)
            cur.execute("GRANT USAGE ON SCHEMA public TO jusoor_membership_reader")
            cur.execute(
                "GRANT SELECT ON public.organization_memberships TO jusoor_membership_reader"
            )
            cur.execute(
                "ALTER TABLE public.organization_memberships ENABLE ROW LEVEL SECURITY"
            )
            cur.execute(
                "ALTER TABLE public.organization_memberships FORCE ROW LEVEL SECURITY"
            )
            cur.execute("""
                CREATE POLICY membership_self_select
                ON public.organization_memberships
                FOR SELECT TO jusoor_membership_reader
                USING (user_id = auth.uid())
            """)
            cur.execute("""
                INSERT INTO public.organization_memberships
                    (organization_id, user_id, role, status)
                VALUES
                    (%s, %s, 'field_agent', 'active'),
                    (%s, %s, 'reviewer', 'active')
            """, (ORG_ONE, USER_ONE, ORG_TWO, USER_TWO))

    yield reader_dsn

    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        with admin.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS public.organization_memberships CASCADE")
            cur.execute("DROP TABLE IF EXISTS public.channel_bindings CASCADE")
            cur.execute("DROP SCHEMA IF EXISTS auth CASCADE")
            cur.execute("REVOKE jusoor_membership_reader FROM jusoor_membership_test_login")
            cur.execute("DROP ROLE jusoor_membership_test_login")
            cur.execute("DROP ROLE jusoor_membership_reader")


def _reader_connection(dsn: str):
    return psycopg.connect(dsn, options="-c role=jusoor_membership_reader")


def test_membership_reader_enforces_rls_and_least_privilege(postgres_membership_reader):
    dsn = postgres_membership_reader
    directory = ReadOnlyMembershipDirectory(lambda: _reader_connection(dsn))

    assert directory.get_active_membership(USER_ONE) == Membership(
        ORG_ONE, Role.CASE_WORKER, active=True
    )
    assert directory.get_active_membership(USER_TWO) == Membership(
        ORG_TWO, Role.REVIEWER, active=True
    )

    with psycopg.connect(dsn, options="-c role=jusoor_membership_reader") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_user, rolbypassrls FROM pg_roles WHERE rolname = current_user"
            )
            assert cur.fetchone() == ("jusoor_membership_reader", False)
            cur.execute(
                "SELECT set_config('request.jwt.claim.sub', %s, true)", (USER_TWO,)
            )
            cur.execute(
                "SELECT user_id::text FROM public.organization_memberships WHERE user_id = %s",
                (USER_ONE,),
            )
            assert cur.fetchall() == []
            cur.execute(
                "SELECT has_table_privilege(current_user, "
                "'public.organization_memberships', 'INSERT')"
            )
            assert cur.fetchone() == (False,)

    with psycopg.connect(dsn, options="-c role=jusoor_membership_reader") as conn:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("""
                    INSERT INTO public.organization_memberships
                        (organization_id, user_id, role, status)
                    VALUES (%s, %s, 'reviewer', 'active')
                """, (ORG_ONE, USER_ONE))

    with psycopg.connect(dsn, options="-c role=jusoor_membership_reader") as conn:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("SELECT * FROM public.channel_bindings")
