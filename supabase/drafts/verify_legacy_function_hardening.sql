-- DRAFT VERIFICATION ONLY — run against an isolated test database
-- AFTER applying 20261209_harden_legacy_functions.sql there.
-- No production connection is required or authorized by this file.

DO $checks$
BEGIN
  IF has_function_privilege('anon', 'public.check_beneficiary_similarity(text,text,text)', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: anon can execute public.check_beneficiary_similarity';
  END IF;
  IF has_function_privilege('authenticated', 'public.check_beneficiary_similarity(text,text,text)', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: authenticated can execute public.check_beneficiary_similarity';
  END IF;
  IF NOT has_function_privilege('service_role', 'public.check_beneficiary_similarity(text,text,text)', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: service_role cannot execute beneficiary similarity';
  END IF;

  IF has_function_privilege('anon', 'public.is_app_admin()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.is_app_admin()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: legacy public.is_app_admin remains callable';
  END IF;
  IF has_function_privilege('anon', 'private.is_app_admin()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: anon can execute private.is_app_admin';
  END IF;
  IF NOT has_function_privilege('authenticated', 'private.is_app_admin()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: authenticated cannot execute policy helper';
  END IF;

  IF has_function_privilege('anon', 'public.notify_telegram()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.notify_telegram()', 'EXECUTE')
     OR has_function_privilege('service_role', 'public.notify_telegram()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: notify_telegram remains directly executable';
  END IF;
  IF has_function_privilege('anon', 'public.rls_auto_enable()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.rls_auto_enable()', 'EXECUTE')
     OR has_function_privilege('service_role', 'public.rls_auto_enable()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: rls_auto_enable remains directly executable';
  END IF;
  IF has_function_privilege('anon', 'public.prevent_audit_events_mutation()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.prevent_audit_events_mutation()', 'EXECUTE')
     OR has_function_privilege('service_role', 'public.prevent_audit_events_mutation()', 'EXECUTE') THEN
    RAISE EXCEPTION 'FAIL: prevent_audit_events_mutation remains directly executable';
  END IF;

  IF has_schema_privilege('anon', 'private', 'USAGE') THEN
    RAISE EXCEPTION 'FAIL: anon has USAGE on private schema';
  END IF;
  IF NOT has_schema_privilege('authenticated', 'private', 'USAGE') THEN
    RAISE EXCEPTION 'FAIL: authenticated lacks USAGE on private schema';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'app_users'
      AND policyname = 'app_users_select_own_or_admin'
      AND qual LIKE '%private.is_app_admin%'
  ) THEN
    RAISE EXCEPTION 'FAIL: SELECT policy not migrated to private.is_app_admin';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'app_users'
      AND policyname = 'app_users_update_admin'
      AND qual LIKE '%private.is_app_admin%'
      AND with_check LIKE '%private.is_app_admin%'
  ) THEN
    RAISE EXCEPTION 'FAIL: UPDATE policy not migrated to private.is_app_admin';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgname = 'trg_notify_telegram'
      AND NOT tgisinternal
  ) THEN
    RAISE EXCEPTION 'FAIL: Telegram notification trigger is missing';
  END IF;
  IF NOT EXISTS (
    SELECT 1
    FROM pg_event_trigger e
    JOIN pg_proc p ON p.oid = e.evtfoid
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = 'rls_auto_enable'
  ) THEN
    RAISE EXCEPTION 'FAIL: RLS event trigger binding is missing';
  END IF;
END;
$checks$;

-- Human-readable metadata output for manual review.
SELECT n.nspname AS function_schema,
       p.proname AS function_name,
       p.proconfig AS function_settings,
       has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_can_execute,
       has_function_privilege('authenticated', p.oid, 'EXECUTE') AS authenticated_can_execute,
       has_function_privilege('service_role', p.oid, 'EXECUTE') AS service_role_can_execute
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE (n.nspname = 'public' AND p.proname IN (
         'check_beneficiary_similarity',
         'is_app_admin',
         'notify_telegram',
         'rls_auto_enable',
         'prevent_audit_events_mutation'
       ))
   OR (n.nspname = 'private' AND p.proname = 'is_app_admin')
ORDER BY n.nspname, p.proname;
