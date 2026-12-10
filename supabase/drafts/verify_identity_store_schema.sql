-- READ-ONLY verification queries for the identity-store draft.
-- Run only on an isolated test project AFTER separately approved application.
-- These queries do not inspect member rows or personal data.

SELECT
  c.relname AS table_name,
  c.relrowsecurity AS rls_enabled,
  c.relforcerowsecurity AS rls_forced
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relname IN ('organization_memberships', 'channel_bindings')
ORDER BY c.relname;

SELECT
  table_name, grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public'
  AND table_name IN ('organization_memberships', 'channel_bindings')
ORDER BY table_name, grantee, privilege_type;

SELECT
  tablename, policyname, roles, cmd, qual, with_check
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename IN ('organization_memberships', 'channel_bindings')
ORDER BY tablename, policyname;

-- Expected: RLS enabled + forced; no anon/authenticated grants; no permissive
-- browser policies; service_role grants only as explicitly reviewed.
-- Also test negative access as anon/authenticated and positive access through
-- the isolated server adapter using synthetic accounts only.
