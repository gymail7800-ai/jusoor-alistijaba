from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = ROOT / "supabase/drafts/20261209_identity_store_schema.sql"
VERIFY_PATH = ROOT / "supabase/drafts/verify_identity_store_schema.sql"


def _sql(path: Path) -> str:
    return re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8")).lower()


def test_identity_schema_remains_a_draft_not_a_migration():
    assert SCHEMA_PATH.exists()
    assert "supabase/migrations" not in str(SCHEMA_PATH)
    sql = _sql(SCHEMA_PATH)
    assert "begin;" in sql and "commit;" in sql
    assert "create table if not exists public.organization_memberships" in sql
    assert "create table if not exists public.channel_bindings" in sql
    assert "create table if not exists public.identity_lifecycle_audit" in sql


def test_memberships_are_tied_to_auth_users_and_organizations():
    sql = _sql(SCHEMA_PATH)
    assert "references auth.users(id)" in sql
    assert "references public.organizations(id)" in sql
    assert "unique (organization_id, user_id)" in sql
    assert "status in ('invited', 'active', 'suspended', 'revoked')" in sql
    assert "approved_by is not null and approved_at is not null" in sql


def test_channel_binding_is_scoped_and_actor_identifier_is_hashed():
    sql = _sql(SCHEMA_PATH)
    assert "actor_ref_hash text not null" in sql
    assert "actor_ref_hash ~ '^[0-9a-f]{64}$'" in sql
    assert "unique (platform, bot_ref, actor_ref_hash)" in sql
    assert "foreign key (organization_id, user_id)" in sql
    assert "references public.organization_memberships (organization_id, user_id)" in sql
    assert "actor_id text" not in sql
    assert "raw_actor" not in sql


def test_identity_tables_force_rls_and_block_browser_roles():
    sql = _sql(SCHEMA_PATH)
    for table in ("organization_memberships", "channel_bindings"):
        assert f"alter table public.{table} enable row level security" in sql
        assert f"alter table public.{table} force row level security" in sql
        assert f"revoke all on table public.{table} from public, anon, authenticated" in sql
        assert f"grant select, insert, update on table public.{table} to jusoor_identity_writer" in sql
        assert f"grant all on table public.{table} to anon" not in sql
        assert f"grant all on table public.{table} to authenticated" not in sql
    assert "alter table public.identity_lifecycle_audit enable row level security" in sql
    assert "alter table public.identity_lifecycle_audit force row level security" in sql
    assert "grant select, insert on table public.identity_lifecycle_audit to jusoor_identity_writer" in sql
    assert "grant update on table public.identity_lifecycle_audit" not in sql
    assert "grant delete on table public.identity_lifecycle_audit" not in sql
    assert "create role jusoor_identity_writer nologin bypassrls" in sql
    assert "create role jusoor_identity_reader nologin bypassrls" in sql
    assert "grant select on table public.organization_memberships to jusoor_identity_reader" in sql
    assert "grant select on table public.channel_bindings to jusoor_identity_reader" in sql
    assert "grant insert on table public.organization_memberships to jusoor_identity_reader" not in sql
    assert "grant select on table public.identity_lifecycle_audit to jusoor_identity_reader" not in sql


def test_verification_script_is_catalog_only_and_checks_rls_grants_policies():
    sql = _sql(VERIFY_PATH)
    assert "pg_class" in sql
    assert "information_schema.role_table_grants" in sql
    assert "pg_policies" in sql
    assert "insert " not in sql
    assert "update " not in sql
    assert "delete " not in sql
