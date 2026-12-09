-- DRAFT ONLY — DO NOT RUN AGAINST PRODUCTION.
-- Target reviewed project: jusoor / qqblgfwujlvvngknaqow
-- Branch: jusoor-v3-development
-- Prepared from read-only catalog inspection on 2026-12-09.
--
-- Preconditions before any use:
-- 1) Apply only to a disposable/local Supabase instance or isolated test project.
-- 2) Confirm the schema "private" is NOT exposed through Supabase Data API settings.
-- 3) Confirm no application code calls public.is_app_admin() directly over RPC.
-- 4) Do NOT revoke check_beneficiary_similarity yet: the deployed/default-branch
--    frontend currently calls it directly. First migrate that flow to a trusted
--    server-side endpoint and smoke-test it, then prepare a separate ACL change.
-- 5) Confirm the current app_users policies below are still exact.
-- 6) Review site_notifications INSERT access and Telegram outbound side effects separately.
-- 7) Take a schema/ACL/policy/trigger backup and have a rollback plan.
--
-- This file is deliberately stored outside supabase/migrations so it cannot
-- be picked up as a normal migration by default.

BEGIN;

-- A private, non-API schema for the narrowly scoped admin predicate.
CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC;
REVOKE ALL ON SCHEMA private FROM anon;
GRANT USAGE ON SCHEMA private TO authenticated;

-- Avoid exposing a SECURITY DEFINER helper in the public API schema.
-- The function returns only a boolean and binds authorization to auth.uid().
CREATE OR REPLACE FUNCTION private.is_app_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $function$
  SELECT EXISTS (
    SELECT 1
    FROM public.app_users AS au
    WHERE (au.auth_uid = auth.uid() OR au.auth_user_id = auth.uid())
      AND au.role = 'admin'
      AND COALESCE(au.status, 'active') = 'active'
  );
$function$;

REVOKE ALL ON FUNCTION private.is_app_admin() FROM PUBLIC;
REVOKE ALL ON FUNCTION private.is_app_admin() FROM anon;
GRANT EXECUTE ON FUNCTION private.is_app_admin() TO authenticated;

-- Preserve the existing app_users policy intent while switching the helper.
-- The SELECT policy still permits users to read their own app_users row.
DROP POLICY IF EXISTS app_users_select_own_or_admin ON public.app_users;
CREATE POLICY app_users_select_own_or_admin
ON public.app_users
FOR SELECT
TO authenticated
USING (
  (auth.uid() = auth_uid)
  OR (auth.uid() = auth_user_id)
  OR private.is_app_admin()
);

DROP POLICY IF EXISTS app_users_update_admin ON public.app_users;
CREATE POLICY app_users_update_admin
ON public.app_users
FOR UPDATE
TO authenticated
USING (private.is_app_admin())
WITH CHECK (private.is_app_admin());

-- Retire the exposed legacy helper only after policies have moved.
REVOKE ALL ON FUNCTION public.is_app_admin() FROM PUBLIC, anon, authenticated;

-- Beneficiary similarity is intentionally NOT changed in this stage.
-- The deployed/default-branch frontend still invokes this function through RPC.
-- Revoke browser execution only after a trusted server-side replacement ships.

-- Trigger-only functions: remove direct RPC execution.
-- Existing trigger/event-trigger bindings are not dropped by these REVOKEs.
ALTER FUNCTION public.notify_telegram() SET search_path = '';
REVOKE ALL ON FUNCTION public.notify_telegram()
  FROM PUBLIC, anon, authenticated, service_role;

ALTER FUNCTION public.rls_auto_enable() SET search_path = '';
REVOKE ALL ON FUNCTION public.rls_auto_enable()
  FROM PUBLIC, anon, authenticated, service_role;

-- Harden the append-only trigger function's inherited session search_path.
ALTER FUNCTION public.prevent_audit_events_mutation() SET search_path = '';
REVOKE ALL ON FUNCTION public.prevent_audit_events_mutation()
  FROM PUBLIC, anon, authenticated, service_role;

COMMIT;

-- Post-apply checks (run only on the isolated test database):
-- 1) Verify anon cannot execute the three trigger/server-only functions.
-- 2) Verify authenticated cannot execute those functions or public.is_app_admin().
-- 3) Verify authenticated can execute private.is_app_admin().
-- 4) Confirm check_beneficiary_similarity remains unchanged in this stage.
-- 4) Verify both app_users policies now reference private.is_app_admin().
-- 5) Verify the trigger trg_notify_telegram and the RLS event trigger remain bound.
-- 6) Verify all five hardened functions have an empty search_path.
--
-- IMPORTANT: This does not fix broad table grants/RLS, Auth leaked-password
-- protection, pg_net extension placement, or authorization to INSERT into
-- site_notifications. Those require separate, behavior-aware remediation.
