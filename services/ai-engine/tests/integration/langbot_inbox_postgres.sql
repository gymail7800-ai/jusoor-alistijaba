\set ON_ERROR_STOP on

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN CREATE ROLE anon NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF;
END
$roles$;

\ir ../../../../supabase/drafts/20261209_langbot_inbox_schema.sql

DO $checks$
DECLARE rls_enabled boolean; rls_forced boolean;
BEGIN
  SELECT c.relrowsecurity, c.relforcerowsecurity INTO rls_enabled, rls_forced
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='public' AND c.relname='langbot_inbound_events';
  IF rls_enabled IS DISTINCT FROM true OR rls_forced IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'LangBot inbox RLS is not enabled and forced';
  END IF;
  IF has_table_privilege('anon','public.langbot_inbound_events','SELECT')
     OR has_table_privilege('anon','public.langbot_inbound_events','INSERT')
     OR has_table_privilege('authenticated','public.langbot_inbound_events','SELECT')
     OR has_table_privilege('authenticated','public.langbot_inbound_events','INSERT')
     OR has_table_privilege('service_role','public.langbot_inbound_events','INSERT') THEN
    RAISE EXCEPTION 'Browser/service role has unexpected LangBot inbox access';
  END IF;
  IF NOT has_table_privilege('jusoor_langbot_ingress','public.langbot_inbound_events','INSERT')
     OR NOT has_column_privilege('jusoor_langbot_ingress','public.langbot_inbound_events','event_id','SELECT')
     OR has_table_privilege('jusoor_langbot_ingress','public.langbot_inbound_events','SELECT')
     OR has_table_privilege('jusoor_langbot_ingress','public.langbot_inbound_events','UPDATE')
     OR has_table_privilege('jusoor_langbot_ingress','public.langbot_inbound_events','DELETE')
     OR (SELECT rolcanlogin FROM pg_roles WHERE rolname='jusoor_langbot_ingress')
     OR NOT (SELECT rolbypassrls FROM pg_roles WHERE rolname='jusoor_langbot_ingress') THEN
    RAISE EXCEPTION 'LangBot ingress role is not NOLOGIN and insert-only';
  END IF;
  IF NOT (SELECT rolcanlogin = false AND rolbypassrls = true FROM pg_roles WHERE rolname='jusoor_langbot_worker')
     OR NOT has_column_privilege('jusoor_langbot_worker','public.langbot_inbound_events','message_text','SELECT')
     OR NOT has_column_privilege('jusoor_langbot_worker','public.langbot_inbound_events','status','UPDATE')
     OR has_table_privilege('jusoor_langbot_worker','public.langbot_inbound_events','INSERT')
     OR has_table_privilege('jusoor_langbot_worker','public.langbot_inbound_events','DELETE')
     OR has_table_privilege('jusoor_langbot_worker','public.langbot_inbound_events','SELECT')
     OR has_column_privilege('jusoor_langbot_worker','public.langbot_inbound_events','message_text','UPDATE') THEN
    RAISE EXCEPTION 'LangBot worker role is not column-scoped and server-only';
  END IF;
END
$checks$;

SET ROLE jusoor_langbot_worker;
DO $worker_column_guard$
BEGIN
  BEGIN
    SELECT * FROM public.langbot_inbound_events;
    RAISE EXCEPTION 'worker role unexpectedly has full-row SELECT';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    UPDATE public.langbot_inbound_events SET message_text='forbidden';
    RAISE EXCEPTION 'worker role unexpectedly has payload UPDATE';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END
$worker_column_guard$;
RESET ROLE;

SET ROLE jusoor_langbot_ingress;
INSERT INTO public.langbot_inbound_events
  (event_id, platform, bot_ref, actor_ref_hash, session_id_hash, session_type, message_text)
VALUES
  (repeat('a',64), 'http_bot', 'bot-main-001', repeat('b',64),
   repeat('c',64), 'person', 'Synthetic test event')
ON CONFLICT (event_id) DO NOTHING;
DO $insert_only$
BEGIN
  BEGIN
    UPDATE public.langbot_inbound_events SET status='processed' WHERE event_id=repeat('a',64);
    RAISE EXCEPTION 'ingress role unexpectedly has UPDATE';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    SELECT * FROM public.langbot_inbound_events;
    RAISE EXCEPTION 'ingress role unexpectedly has SELECT';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END
$insert_only$;
RESET ROLE;

-- Keep the schema-only fixture from being claimed by worker integration tests.
DELETE FROM public.langbot_inbound_events WHERE event_id=repeat('a',64);

SELECT 'LangBot inbox PostgreSQL schema checks passed' AS result;
