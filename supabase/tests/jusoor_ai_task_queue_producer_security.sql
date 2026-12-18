DO $$
BEGIN
  IF NOT has_column_privilege('jusoor_ai_task_producer','public.jusoor_ai_tasks','id','SELECT') THEN
    RAISE EXCEPTION 'producer must be able to read generated task id';
  END IF;
  IF has_column_privilege('anon','public.jusoor_ai_tasks','id','SELECT')
     OR has_column_privilege('authenticated','public.jusoor_ai_tasks','id','SELECT')
     OR has_column_privilege('service_role','public.jusoor_ai_tasks','id','SELECT') THEN
    RAISE EXCEPTION 'public and generic service roles must not read queue task ids';
  END IF;
END $$;
