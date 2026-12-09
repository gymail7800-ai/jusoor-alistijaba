-- SYNTHETIC TEST ONLY. Disposable PostgreSQL CI fixture.
-- This validates the draft's syntax, ACLs, policy rewiring, and trigger bindings.
-- It does not prove compatibility with the live Supabase schema.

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

CREATE SCHEMA auth;
CREATE FUNCTION auth.uid()
RETURNS uuid LANGUAGE sql STABLE
AS $$ SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
GRANT USAGE ON SCHEMA auth TO authenticated;
GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated;

CREATE TABLE public.app_users (
  id uuid PRIMARY KEY,
  auth_uid uuid,
  auth_user_id uuid,
  role text NOT NULL,
  status text
);
INSERT INTO public.app_users VALUES
  ('00000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-000000000001',
   '00000000-0000-4000-8000-000000000001', 'admin', 'active'),
  ('00000000-0000-4000-8000-000000000002',
   '00000000-0000-4000-8000-000000000002',
   '00000000-0000-4000-8000-000000000002', 'rep', 'active');

ALTER TABLE public.app_users ENABLE ROW LEVEL SECURITY;
CREATE POLICY app_users_select_own_or_admin ON public.app_users
  FOR SELECT TO authenticated
  USING (auth.uid() = auth_uid OR auth.uid() = auth_user_id);
CREATE POLICY app_users_update_admin ON public.app_users
  FOR UPDATE TO authenticated
  USING (false) WITH CHECK (false);
GRANT SELECT, UPDATE ON public.app_users TO authenticated;

CREATE FUNCTION public.is_app_admin()
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.app_users au
    WHERE (au.auth_uid = auth.uid() OR au.auth_user_id = auth.uid())
      AND au.role = 'admin' AND COALESCE(au.status, 'active') = 'active'
  )
$$;

CREATE TABLE public.site_notifications(id bigint GENERATED ALWAYS AS IDENTITY, body text);
CREATE FUNCTION public.notify_telegram()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
AS $$ BEGIN RETURN NEW; END $$;
CREATE TRIGGER trg_notify_telegram
AFTER INSERT ON public.site_notifications
FOR EACH ROW EXECUTE FUNCTION public.notify_telegram();
GRANT INSERT ON public.site_notifications TO service_role;

CREATE TABLE public.audit_events(id bigint GENERATED ALWAYS AS IDENTITY, body text);
CREATE FUNCTION public.prevent_audit_events_mutation()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
AS $$ BEGIN RAISE EXCEPTION 'synthetic audit append-only guard'; END $$;
CREATE TRIGGER trg_prevent_audit_events_mutation
BEFORE UPDATE OR DELETE ON public.audit_events
FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_events_mutation();
GRANT UPDATE, DELETE ON public.audit_events TO service_role;
INSERT INTO public.audit_events(body) VALUES ('synthetic immutable row');

CREATE FUNCTION public.rls_auto_enable()
RETURNS event_trigger LANGUAGE plpgsql SECURITY DEFINER
AS $$ BEGIN NULL; END $$;
CREATE EVENT TRIGGER synthetic_rls_auto_enable
ON ddl_command_end EXECUTE FUNCTION public.rls_auto_enable();

CREATE FUNCTION public.check_beneficiary_similarity(text, text, text)
RETURNS boolean LANGUAGE sql STABLE
AS $$ SELECT false $$;

-- Establish the exact legacy policy names the draft expects to replace.
-- Apply the draft only in this ephemeral test database.
\ir ../drafts/20261209_harden_legacy_functions.sql

-- Execute the separate verification script after applying the draft.
\ir ../drafts/verify_legacy_function_hardening.sql

-- Verify the private helper still computes the server-owned role predicate.
SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub',
  '00000000-0000-4000-8000-000000000001', false);
DO $admin_check$
BEGIN
  IF public.is_app_admin() THEN
    RAISE EXCEPTION 'FAIL: public legacy helper should not be executable';
  END IF;
  IF private.is_app_admin() IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'FAIL: private helper did not identify synthetic admin';
  END IF;
END
$admin_check$;
SELECT set_config('request.jwt.claim.sub',
  '00000000-0000-4000-8000-000000000002', false);
DO $rep_check$
BEGIN
  IF private.is_app_admin() IS DISTINCT FROM false THEN
    RAISE EXCEPTION 'FAIL: private helper elevated synthetic rep';
  END IF;
END
$rep_check$;
RESET ROLE;

-- Trigger execution remains functional after direct EXECUTE is revoked.
SET ROLE service_role;
INSERT INTO public.site_notifications(body) VALUES ('synthetic trigger smoke test');
DO $trigger_check$
BEGIN
  BEGIN
    UPDATE public.audit_events SET body = 'tampered';
    RAISE EXCEPTION 'FAIL: append-only trigger did not block UPDATE';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM = 'FAIL: append-only trigger did not block UPDATE' THEN
      RAISE;
    END IF;
  END;
END
$trigger_check$;
RESET ROLE;

SELECT 'PASS: synthetic legacy function ACL and trigger hardening checks' AS result;
