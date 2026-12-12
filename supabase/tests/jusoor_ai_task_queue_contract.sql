-- Catalog-level acceptance checks for 20261212000100_jusoor_ai_task_queue.sql.
-- Run only against a disposable development/test database after applying the migration.
-- This file does not create sample beneficiary data or perform queue operations.

DO $$
DECLARE
  v_count integer;
BEGIN
  IF to_regclass('public.jusoor_ai_tasks') IS NULL THEN
    RAISE EXCEPTION 'missing public.jusoor_ai_tasks';
  END IF;
  IF to_regclass('public.jusoor_ai_task_events') IS NULL THEN
    RAISE EXCEPTION 'missing public.jusoor_ai_task_events';
  END IF;

  SELECT count(*) INTO v_count
  FROM pg_constraint
  WHERE conrelid = 'public.jusoor_ai_tasks'::regclass
    AND conname IN (
      'jusoor_ai_tasks_lease_consistent',
      'jusoor_ai_tasks_terminal_consistent',
      'jusoor_ai_tasks_attempt_limit'
    );
  IF v_count <> 3 THEN
    RAISE EXCEPTION 'expected queue lifecycle constraints, found %', v_count;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname='public' AND indexname='jusoor_ai_tasks_ready_idx'
  ) OR NOT EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname='public' AND indexname='jusoor_ai_tasks_expired_lease_idx'
  ) THEN
    RAISE EXCEPTION 'missing ready/expired-lease indexes';
  END IF;

  IF NOT (SELECT relrowsecurity AND relforcerowsecurity
          FROM pg_class WHERE oid='public.jusoor_ai_tasks'::regclass) THEN
    RAISE EXCEPTION 'queue RLS and FORCE RLS must both be enabled';
  END IF;
  IF NOT (SELECT relrowsecurity AND relforcerowsecurity
          FROM pg_class WHERE oid='public.jusoor_ai_task_events'::regclass) THEN
    RAISE EXCEPTION 'event RLS and FORCE RLS must both be enabled';
  END IF;

  IF has_table_privilege('anon','public.jusoor_ai_tasks','SELECT')
    OR has_table_privilege('authenticated','public.jusoor_ai_tasks','SELECT')
    OR has_table_privilege('service_role','public.jusoor_ai_tasks','SELECT') THEN
    RAISE EXCEPTION 'public/client/service_role access must remain revoked';
  END IF;
  IF has_table_privilege('jusoor_ai_task_producer','public.jusoor_ai_tasks','UPDATE')
    OR has_table_privilege('jusoor_ai_task_producer','public.jusoor_ai_tasks','DELETE') THEN
    RAISE EXCEPTION 'producer must not mutate or delete queued tasks';
  END IF;
  IF has_table_privilege('jusoor_ai_task_worker','public.jusoor_ai_task_events','UPDATE')
    OR has_table_privilege('jusoor_ai_task_worker','public.jusoor_ai_task_events','DELETE') THEN
    RAISE EXCEPTION 'worker must not alter or delete audit events';
  END IF;
END
$$;
