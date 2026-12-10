-- Synthetic PostgreSQL CI fixture for the tracked Jusoor gateway migration.
-- This is an ephemeral local PostgreSQL database only; no Supabase project is touched.
\set ON_ERROR_STOP on

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF;
END
$roles$;

CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY);
CREATE OR REPLACE FUNCTION auth.uid()
RETURNS uuid LANGUAGE sql STABLE
AS $function$ SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid $function$;



\ir ../migrations/20261210000100_jusoor_gateway_foundation.sql
\ir ../migrations/20261210000200_narrow_identity_writer_privileges.sql
\ir ../migrations/20261210000300_authenticated_identity_read_policies.sql

DO $assertions$
DECLARE
  table_name text;
  expected_tables text[] := ARRAY[
    'organizations','organization_memberships','channel_bindings',
    'identity_lifecycle_audit','gateway_approval_requests',
    'gateway_approval_events','gateway_execution_outbox',
    'gateway_execution_events'
  ];
  role_name text;
BEGIN
  FOREACH table_name IN ARRAY expected_tables LOOP
    IF to_regclass('public.' || table_name) IS NULL THEN
      RAISE EXCEPTION 'Missing expected table: %', table_name;
    END IF;
    IF NOT (SELECT relrowsecurity AND relforcerowsecurity
            FROM pg_class WHERE oid=to_regclass('public.' || table_name)) THEN
      RAISE EXCEPTION 'RLS not enabled and forced on %', table_name;
    END IF;
    IF has_table_privilege('anon','public.' || table_name,'SELECT')
       OR has_table_privilege('service_role','public.' || table_name,'SELECT')
       OR (
         table_name IN ('organizations','organization_memberships')
         AND NOT has_table_privilege('authenticated','public.' || table_name,'SELECT')
       )
       OR (
         table_name NOT IN ('organizations','organization_memberships')
         AND has_table_privilege('authenticated','public.' || table_name,'SELECT')
       ) THEN
      RAISE EXCEPTION 'Unexpected browser/service SELECT privilege on %', table_name;
    END IF;
  END LOOP;

  FOREACH role_name IN ARRAY ARRAY[
    'jusoor_identity_writer','jusoor_identity_reader',
    'jusoor_approval_service','jusoor_execution_worker',
    'jusoor_execution_reader','jusoor_execution_authorizer'
  ] LOOP
    IF (SELECT rolcanlogin FROM pg_roles WHERE rolname=role_name)
       OR NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname=role_name) THEN
      RAISE EXCEPTION 'Backend role % must be NOLOGIN and BYPASSRLS', role_name;
    END IF;
  END LOOP;

  IF has_column_privilege('jusoor_identity_writer','public.organization_memberships','role','UPDATE')
     OR has_column_privilege('jusoor_identity_writer','public.organization_memberships','organization_id','UPDATE')
     OR has_column_privilege('jusoor_identity_writer','public.channel_bindings','actor_ref_hash','UPDATE')
     OR has_table_privilege('jusoor_identity_writer','public.identity_lifecycle_audit','UPDATE')
     OR has_table_privilege('jusoor_identity_writer','public.identity_lifecycle_audit','DELETE') THEN
    RAISE EXCEPTION 'Identity writer has excessive privileges';
  END IF;

  IF NOT has_column_privilege('jusoor_identity_writer','public.organization_memberships','status','UPDATE')
     OR NOT has_column_privilege('jusoor_identity_writer','public.channel_bindings','status','UPDATE')
     OR NOT has_column_privilege('jusoor_identity_writer','public.identity_lifecycle_audit','event_ref','INSERT') THEN
    RAISE EXCEPTION 'Identity writer is missing required narrow privileges';
  END IF;

  IF EXISTS (
    SELECT 1 FROM pg_auth_members m
    JOIN pg_roles granted ON granted.oid=m.roleid
    JOIN pg_roles member ON member.oid=m.member
    WHERE granted.rolname LIKE 'jusoor_%' AND member.rolname <> 'postgres'
  ) THEN
    RAISE EXCEPTION 'Privileged backend role is granted to a non-postgres role';
  END IF;
END
$assertions$;


-- Verify every column-level permission consumed by the Python DB-API adapters.
DO $adapter_grants$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM (VALUES
      ('jusoor_identity_writer','organization_memberships','id','SELECT'),
      ('jusoor_identity_writer','organization_memberships','organization_id','SELECT'),
      ('jusoor_identity_writer','organization_memberships','user_id','SELECT'),
      ('jusoor_identity_writer','organization_memberships','role','SELECT'),
      ('jusoor_identity_writer','organization_memberships','status','SELECT'),
      ('jusoor_identity_writer','organization_memberships','created_by','SELECT'),
      ('jusoor_identity_writer','organization_memberships','approved_by','SELECT'),
      ('jusoor_identity_writer','organization_memberships','approved_at','SELECT'),
      ('jusoor_identity_writer','organization_memberships','status','UPDATE'),
      ('jusoor_identity_writer','organization_memberships','approved_by','UPDATE'),
      ('jusoor_identity_writer','organization_memberships','approved_at','UPDATE'),
      ('jusoor_identity_writer','organization_memberships','updated_at','UPDATE'),
      ('jusoor_identity_writer','channel_bindings','id','SELECT'),
      ('jusoor_identity_writer','channel_bindings','actor_ref_hash','SELECT'),
      ('jusoor_identity_writer','channel_bindings','revoked_at','UPDATE'),
      ('jusoor_identity_writer','identity_lifecycle_audit','event_ref','INSERT'),
      ('jusoor_approval_service','organization_memberships','user_id','SELECT'),
      ('jusoor_approval_service','organization_memberships','role','SELECT'),
      ('jusoor_approval_service','organization_memberships','status','SELECT'),
      ('jusoor_approval_service','organization_memberships','id','UPDATE'),
      ('jusoor_approval_service','gateway_approval_requests','id','SELECT'),
      ('jusoor_approval_service','gateway_approval_requests','created_at','SELECT'),
      ('jusoor_approval_service','gateway_approval_requests','status','UPDATE'),
      ('jusoor_approval_service','gateway_approval_requests','consumed_at','UPDATE'),
      ('jusoor_approval_service','gateway_approval_events','approval_id','INSERT'),
      ('jusoor_approval_service','gateway_execution_outbox','id','SELECT'),
      ('jusoor_approval_service','gateway_execution_outbox','idempotency_key','SELECT'),
      ('jusoor_approval_service','gateway_execution_outbox','approval_id','INSERT'),
      ('jusoor_approval_service','gateway_execution_events','execution_id','INSERT'),
      ('jusoor_execution_worker','gateway_execution_outbox','created_at','SELECT'),
      ('jusoor_execution_worker','gateway_execution_outbox','lease_token','SELECT'),
      ('jusoor_execution_worker','gateway_execution_outbox','attempt_count','SELECT'),
      ('jusoor_execution_worker','gateway_execution_outbox','lease_expires_at','SELECT'),
      ('jusoor_execution_worker','gateway_execution_outbox','status','UPDATE'),
      ('jusoor_execution_worker','gateway_execution_outbox','finished_at','UPDATE'),
      ('jusoor_execution_worker','gateway_execution_events','event_type','INSERT'),
      ('jusoor_execution_authorizer','organization_memberships','user_id','SELECT'),
      ('jusoor_execution_authorizer','organization_memberships','role','SELECT'),
      ('jusoor_execution_authorizer','gateway_approval_requests','intent_digest','SELECT'),
      ('jusoor_execution_reader','gateway_execution_outbox','requester_user_id','SELECT'),
      ('jusoor_execution_reader','gateway_execution_outbox','status','SELECT'),
      ('jusoor_identity_reader','organization_memberships','user_id','SELECT'),
      ('jusoor_identity_reader','channel_bindings','actor_ref_hash','SELECT')
    ) AS required(role_name, table_name, column_name, privilege)
    WHERE NOT has_column_privilege(
      role_name, format('public.%I', table_name), column_name, privilege
    )
  ) THEN
    RAISE EXCEPTION 'A backend adapter is missing a required column privilege';
  END IF;

  IF has_column_privilege(
       'jusoor_approval_service','public.organization_memberships','status','UPDATE'
     )
     OR has_column_privilege(
       'jusoor_approval_service','public.organization_memberships','role','UPDATE'
     )
     OR has_column_privilege(
       'jusoor_execution_worker','public.gateway_execution_outbox','idempotency_key','UPDATE'
     )
     OR has_column_privilege(
       'jusoor_execution_worker','public.gateway_execution_outbox','approval_id','UPDATE'
     )
     OR has_table_privilege(
       'jusoor_execution_worker','public.gateway_execution_outbox','DELETE'
     ) THEN
    RAISE EXCEPTION 'A backend adapter has an unexpected write privilege';
  END IF;
END
$adapter_grants$;


-- Synthetic authenticated-user RLS checks. No real identities or records.
INSERT INTO auth.users(id) VALUES
 ('00000000-0000-4000-8000-000000000001'),
 ('00000000-0000-4000-8000-000000000002')
ON CONFLICT DO NOTHING;
INSERT INTO public.organizations(id,name) VALUES
 ('10000000-0000-4000-8000-000000000001','Synthetic Alpha'),
 ('20000000-0000-4000-8000-000000000002','Synthetic Beta')
ON CONFLICT DO NOTHING;
INSERT INTO public.organization_memberships
 (organization_id,user_id,role,status,created_by,approved_by,approved_at)
VALUES
 ('10000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000001','field_agent','active','00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000001',now()),
 ('20000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','donor','invited','00000000-0000-4000-8000-000000000001',NULL,NULL),
 ('20000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000002','field_agent','active','00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000002',now())
ON CONFLICT (organization_id,user_id) DO NOTHING;

GRANT USAGE ON SCHEMA auth TO authenticated;
GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated;

SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','00000000-0000-4000-8000-000000000001',false);
DO $rls_checks$
DECLARE n integer;
BEGIN
 SELECT count(*) INTO n FROM public.organization_memberships;
 IF n <> 2 THEN RAISE EXCEPTION 'FAIL: user A must see exactly own 2 memberships; got %',n; END IF;
 SELECT count(*) INTO n FROM public.organizations;
 IF n <> 1 THEN RAISE EXCEPTION 'FAIL: user A must see only active organization Alpha; got %',n; END IF;
 IF EXISTS (SELECT 1 FROM public.organizations WHERE id='20000000-0000-4000-8000-000000000002') THEN
   RAISE EXCEPTION 'FAIL: user A can see organization Beta';
 END IF;
 IF has_table_privilege(current_user,'public.organizations','INSERT')
    OR has_table_privilege(current_user,'public.organizations','UPDATE')
    OR has_table_privilege(current_user,'public.organizations','DELETE')
    OR has_table_privilege(current_user,'public.organization_memberships','INSERT')
    OR has_table_privilege(current_user,'public.organization_memberships','UPDATE')
    OR has_table_privilege(current_user,'public.organization_memberships','DELETE') THEN
   RAISE EXCEPTION 'FAIL: authenticated has identity write privileges';
 END IF;
 IF has_table_privilege(current_user,'public.channel_bindings','SELECT')
    OR has_table_privilege(current_user,'public.identity_lifecycle_audit','SELECT')
    OR has_table_privilege(current_user,'public.gateway_approval_requests','SELECT')
    OR has_table_privilege(current_user,'public.gateway_execution_outbox','SELECT') THEN
   RAISE EXCEPTION 'FAIL: authenticated can read backend-only tables';
 END IF;
END
$rls_checks$;
RESET ROLE;

SET ROLE anon;
DO $anon_checks$
BEGIN
 IF has_table_privilege(current_user,'public.organizations','SELECT')
    OR has_table_privilege(current_user,'public.organization_memberships','SELECT') THEN
   RAISE EXCEPTION 'FAIL: anon can read identity tables';
 END IF;
END
$anon_checks$;
RESET ROLE;

DO $policy_checks$
DECLARE n integer;
BEGIN
 SELECT count(*) INTO n FROM pg_policies
 WHERE schemaname='public' AND tablename IN
 ('channel_bindings','identity_lifecycle_audit','gateway_approval_requests',
  'gateway_approval_events','gateway_execution_outbox','gateway_execution_events');
 IF n <> 0 THEN RAISE EXCEPTION 'FAIL: internal tables must remain policy-closed'; END IF;
END
$policy_checks$;


SELECT 'PASS: gateway foundation, scoped identity RLS, deny-by-default backend tables, and least-privilege grants' AS result;
