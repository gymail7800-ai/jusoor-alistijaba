-- Disposable PostgreSQL integration fixture for the identity-store draft.
-- Executed only inside an ephemeral GitHub Actions PostgreSQL service container.
\set ON_ERROR_STOP on

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE SCHEMA IF NOT EXISTS auth;
CREATE TABLE IF NOT EXISTS auth.users (
  id uuid PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS public.organizations (
  id uuid PRIMARY KEY
);

\ir ../../../../supabase/drafts/20261209_identity_store_schema.sql

DO $assertions$
DECLARE
  memberships_rls boolean;
  memberships_force boolean;
  bindings_rls boolean;
  bindings_force boolean;
  audit_rls boolean;
  audit_force boolean;
BEGIN
  SELECT c.relrowsecurity, c.relforcerowsecurity
    INTO memberships_rls, memberships_force
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relname = 'organization_memberships';

  SELECT c.relrowsecurity, c.relforcerowsecurity
    INTO bindings_rls, bindings_force
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relname = 'channel_bindings';

  SELECT c.relrowsecurity, c.relforcerowsecurity INTO audit_rls, audit_force
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relname = 'identity_lifecycle_audit';
  IF memberships_rls IS DISTINCT FROM true OR memberships_force IS DISTINCT FROM true
     OR bindings_rls IS DISTINCT FROM true OR bindings_force IS DISTINCT FROM true
     OR audit_rls IS DISTINCT FROM true OR audit_force IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'RLS is not enabled and forced on all identity tables';
  END IF;

  IF has_table_privilege('anon', 'public.organization_memberships', 'SELECT')
     OR has_table_privilege('anon', 'public.organization_memberships', 'INSERT')
     OR has_table_privilege('authenticated', 'public.organization_memberships', 'SELECT')
     OR has_table_privilege('authenticated', 'public.organization_memberships', 'UPDATE')
     OR has_table_privilege('anon', 'public.channel_bindings', 'SELECT')
     OR has_table_privilege('anon', 'public.channel_bindings', 'INSERT')
     OR has_table_privilege('authenticated', 'public.channel_bindings', 'SELECT')
     OR has_table_privilege('authenticated', 'public.channel_bindings', 'UPDATE')
     OR has_table_privilege('anon', 'public.identity_lifecycle_audit', 'SELECT')
     OR has_table_privilege('authenticated', 'public.identity_lifecycle_audit', 'INSERT') THEN
    RAISE EXCEPTION 'Browser role has unexpected identity table privilege';
  END IF;

  IF NOT has_table_privilege('jusoor_identity_writer', 'public.organization_memberships', 'SELECT')
     OR NOT has_table_privilege('jusoor_identity_writer', 'public.organization_memberships', 'INSERT')
     OR NOT has_table_privilege('jusoor_identity_writer', 'public.channel_bindings', 'UPDATE')
     OR NOT has_table_privilege('jusoor_identity_writer', 'public.identity_lifecycle_audit', 'INSERT')
     OR has_table_privilege('jusoor_identity_writer', 'public.identity_lifecycle_audit', 'UPDATE')
     OR has_table_privilege('jusoor_identity_writer', 'public.identity_lifecycle_audit', 'DELETE') THEN
    RAISE EXCEPTION 'Dedicated writer grants are too broad or incomplete';
  END IF;
  IF (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'jusoor_identity_writer')
     OR NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname = 'jusoor_identity_writer') THEN
    RAISE EXCEPTION 'Writer role must be NOLOGIN and BYPASSRLS';
  END IF;
  IF (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'jusoor_identity_reader')
     OR NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname = 'jusoor_identity_reader')
     OR NOT has_table_privilege('jusoor_identity_reader', 'public.organization_memberships', 'SELECT')
     OR NOT has_table_privilege('jusoor_identity_reader', 'public.channel_bindings', 'SELECT')
     OR has_table_privilege('jusoor_identity_reader', 'public.organization_memberships', 'INSERT')
     OR has_table_privilege('jusoor_identity_reader', 'public.channel_bindings', 'UPDATE')
     OR has_table_privilege('jusoor_identity_reader', 'public.identity_lifecycle_audit', 'SELECT') THEN
    RAISE EXCEPTION 'Resolver role is not read-only and table-scoped';
  END IF;
END
$assertions$;

-- Resolver role can read lookup tables but cannot mutate or read audit.
SET ROLE jusoor_identity_reader;
DO $reader_access$
BEGIN
  PERFORM 1 FROM public.organization_memberships LIMIT 1;
  PERFORM 1 FROM public.channel_bindings LIMIT 1;
  BEGIN
    INSERT INTO public.organization_memberships
      (organization_id, user_id, role) VALUES
      ('10000000-0000-4000-8000-000000000001',
       '00000000-0000-4000-8000-000000000001', 'field_agent');
    RAISE EXCEPTION 'resolver unexpectedly has INSERT';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    PERFORM 1 FROM public.identity_lifecycle_audit;
    RAISE EXCEPTION 'resolver unexpectedly has audit SELECT';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END
$reader_access$;
RESET ROLE;

-- Exercise actual privilege denial under browser roles.
SET ROLE anon;
DO $anon_denied$
BEGIN
  BEGIN
    PERFORM 1 FROM public.organization_memberships;
    RAISE EXCEPTION 'anon unexpectedly read organization_memberships';
  EXCEPTION WHEN insufficient_privilege THEN
    NULL;
  END;
END
$anon_denied$;
RESET ROLE;

SET ROLE authenticated;
DO $authenticated_denied$
BEGIN
  BEGIN
    PERFORM 1 FROM public.channel_bindings;
    RAISE EXCEPTION 'authenticated unexpectedly read channel_bindings';
  EXCEPTION WHEN insufficient_privilege THEN
    NULL;
  END;
END
$authenticated_denied$;
RESET ROLE;

-- Synthetic integrity tests. All rows are disposable and local to this CI job.
INSERT INTO auth.users(id) VALUES
  ('00000000-0000-4000-8000-000000000001'),
  ('00000000-0000-4000-8000-000000000002');
INSERT INTO public.organizations(id) VALUES
  ('10000000-0000-4000-8000-000000000001'),
  ('10000000-0000-4000-8000-000000000002');

INSERT INTO public.organization_memberships
  (organization_id, user_id, role, status, approved_by, approved_at)
VALUES
  ('10000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-000000000001',
   'field_agent', 'active',
   '00000000-0000-4000-8000-000000000002', now());

DO $integrity$
BEGIN
  BEGIN
    INSERT INTO public.organization_memberships
      (organization_id, user_id, role)
    VALUES
      ('10000000-0000-4000-8000-000000000001',
       '00000000-0000-4000-8000-000000000001',
       'reviewer');
    RAISE EXCEPTION 'Duplicate organization membership unexpectedly accepted';
  EXCEPTION WHEN unique_violation THEN
    NULL;
  END;

  BEGIN
    INSERT INTO public.organization_memberships
      (organization_id, user_id, role, status)
    VALUES
      ('10000000-0000-4000-8000-000000000002',
       '00000000-0000-4000-8000-000000000002',
       'field_agent', 'active');
    RAISE EXCEPTION 'Unapproved active membership unexpectedly accepted';
  EXCEPTION WHEN check_violation THEN
    NULL;
  END;

  BEGIN
    INSERT INTO public.channel_bindings
      (organization_id, user_id, platform, bot_ref, actor_ref_hash)
    VALUES
      ('10000000-0000-4000-8000-000000000002',
       '00000000-0000-4000-8000-000000000001',
       'telegram', 'bot-test', repeat('a', 64));
    RAISE EXCEPTION 'Cross-organization channel binding unexpectedly accepted';
  EXCEPTION WHEN foreign_key_violation THEN
    NULL;
  END;

  BEGIN
    INSERT INTO public.channel_bindings
      (organization_id, user_id, platform, bot_ref, actor_ref_hash, status,
       activated_at, activated_by)
    VALUES
      ('10000000-0000-4000-8000-000000000001',
       '00000000-0000-4000-8000-000000000001',
       'telegram', 'bot-test', 'not-a-valid-hmac', 'active', now(),
       '00000000-0000-4000-8000-000000000002');
    RAISE EXCEPTION 'Invalid actor hash unexpectedly accepted';
  EXCEPTION WHEN check_violation THEN
    NULL;
  END;
END
$integrity$;

INSERT INTO public.channel_bindings
  (organization_id, user_id, platform, bot_ref, actor_ref_hash, status,
   activated_at, activated_by)
VALUES
  ('10000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-000000000001',
   'telegram', 'bot-test', repeat('b', 64), 'active', now(),
   '00000000-0000-4000-8000-000000000002');

DO $unique_binding$
BEGIN
  BEGIN
    INSERT INTO public.channel_bindings
      (organization_id, user_id, platform, bot_ref, actor_ref_hash)
    VALUES
      ('10000000-0000-4000-8000-000000000001',
       '00000000-0000-4000-8000-000000000001',
       'telegram', 'bot-test', repeat('b', 64));
    RAISE EXCEPTION 'Duplicate platform/bot/actor binding unexpectedly accepted';
  EXCEPTION WHEN unique_violation THEN
    NULL;
  END;
END
$unique_binding$;

SET ROLE jusoor_identity_writer;
DO $writer_access$
BEGIN
  PERFORM 1 FROM public.organization_memberships LIMIT 1;
  PERFORM 1 FROM public.channel_bindings LIMIT 1;
  PERFORM 1 FROM public.identity_lifecycle_audit LIMIT 1;
  BEGIN
    UPDATE public.identity_lifecycle_audit SET action = action WHERE false;
    RAISE EXCEPTION 'writer unexpectedly has audit UPDATE';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END
$writer_access$;
RESET ROLE;
SELECT 'identity-store PostgreSQL integration checks passed' AS result;
