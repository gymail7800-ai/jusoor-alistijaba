DO $$
BEGIN
  IF (SELECT rolbypassrls FROM pg_roles WHERE rolname='jusoor_ai_task_producer')
     OR (SELECT rolbypassrls FROM pg_roles WHERE rolname='jusoor_ai_task_worker') THEN
    RAISE EXCEPTION 'queue roles must not bypass RLS';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='jusoor_ai_tasks' AND policyname='jusoor_ai_tasks_producer_insert' AND roles @> ARRAY['jusoor_ai_task_producer']::name[]) THEN
    RAISE EXCEPTION 'missing producer insert policy';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='jusoor_ai_tasks' AND policyname='jusoor_ai_tasks_worker_update' AND roles @> ARRAY['jusoor_ai_task_worker']::name[]) THEN
    RAISE EXCEPTION 'missing worker update policy';
  END IF;
  IF has_table_privilege('anon','public.jusoor_ai_tasks','SELECT')
     OR has_table_privilege('authenticated','public.jusoor_ai_tasks','SELECT')
     OR has_table_privilege('service_role','public.jusoor_ai_tasks','SELECT') THEN
    RAISE EXCEPTION 'public and generic service roles must not access queue';
  END IF;
END $$;