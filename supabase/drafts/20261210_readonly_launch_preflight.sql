-- READ-ONLY LAUNCH PREFLIGHT — metadata only.
-- Run against a disposable/isolated Supabase target first.
-- Do not run against production until an explicit approved review window.
-- This script contains SELECT statements only. It does not inspect table rows,
-- beneficiary data, PII values, secrets, or application JSON payloads.

-- 1) Public tables and RLS posture.
SELECT
  n.nspname AS schema_name,
  c.relname AS table_name,
  c.relrowsecurity AS rls_enabled,
  c.relforcerowsecurity AS rls_forced,
  c.relkind AS relation_kind
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p', 'v', 'm')
ORDER BY c.relname;

-- 2) Policy definitions (metadata only); inspect permissive policies carefully.
SELECT
  schemaname,
  tablename,
  policyname,
  permissive,
  roles,
  cmd,
  qual,
  with_check
FROM pg_policies
WHERE schemaname = 'public'
ORDER BY tablename, policyname;

-- 3) Table-level grants in public; RLS and SQL grants are separate controls.
SELECT
  table_schema,
  table_name,
  grantee,
  privilege_type,
  is_grantable
FROM information_schema.role_table_grants
WHERE table_schema = 'public'
ORDER BY table_name, grantee, privilege_type;

-- 4) SECURITY DEFINER functions and execution privileges.
SELECT
  n.nspname AS function_schema,
  p.proname AS function_name,
  pg_get_function_identity_arguments(p.oid) AS identity_arguments,
  pg_get_userbyid(p.proowner) AS owner_name,
  p.prosecdef AS security_definer,
  p.proconfig AS function_settings,
  has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_execute,
  has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_execute,
  has_function_privilege('service_role', p.oid, 'EXECUTE') AS service_role_execute
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
  AND p.prosecdef
ORDER BY p.proname, identity_arguments;

-- 5) Trigger bindings (names and function identities only).
SELECT
  ns.nspname AS table_schema,
  cls.relname AS table_name,
  trg.tgname AS trigger_name,
  trg.tgenabled AS trigger_enabled,
  pn.nspname AS function_schema,
  pr.proname AS function_name
FROM pg_trigger trg
JOIN pg_class cls ON cls.oid = trg.tgrelid
JOIN pg_namespace ns ON ns.oid = cls.relnamespace
JOIN pg_proc pr ON pr.oid = trg.tgfoid
JOIN pg_namespace pn ON pn.oid = pr.pronamespace
WHERE NOT trg.tgisinternal
  AND ns.nspname IN ('public', 'storage')
ORDER BY ns.nspname, cls.relname, trg.tgname;

-- 6) Storage bucket metadata only; does not list or read objects.
SELECT id, name, public, file_size_limit, allowed_mime_types
FROM storage.buckets
ORDER BY name;

-- 7) Installed extensions and their schemas.
SELECT
  e.extname AS extension_name,
  n.nspname AS extension_schema,
  e.extversion AS extension_version
FROM pg_extension e
JOIN pg_namespace n ON n.oid = e.extnamespace
ORDER BY e.extname;

-- Manual dashboard checks (not represented by SQL above):
-- * Auth leaked-password protection, confirmation, MFA and rate limits.
-- * Exposed schemas and Data API exposure settings.
-- * Edge Function deployment/version and secret names (never values).
-- * Backup retention, point-in-time recovery entitlement, and restore test.
-- * Hosting/domain/DNS and GitHub Pages build/deployment settings.
