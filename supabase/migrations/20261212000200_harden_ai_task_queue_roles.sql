-- Remove BYPASSRLS from internal queue roles and add explicit role-scoped policies.
-- Dedicated roles remain NOLOGIN until a server-only connection mechanism is reviewed.
BEGIN;
ALTER ROLE jusoor_ai_task_producer NOBYPASSRLS;
ALTER ROLE jusoor_ai_task_worker NOBYPASSRLS;
DROP POLICY IF EXISTS jusoor_ai_tasks_producer_insert ON public.jusoor_ai_tasks;
CREATE POLICY jusoor_ai_tasks_producer_insert ON public.jusoor_ai_tasks
  FOR INSERT TO jusoor_ai_task_producer WITH CHECK (status='queued' AND attempt_count=0);
DROP POLICY IF EXISTS jusoor_ai_tasks_producer_select ON public.jusoor_ai_tasks;
CREATE POLICY jusoor_ai_tasks_producer_select ON public.jusoor_ai_tasks
  FOR SELECT TO jusoor_ai_task_producer USING (true);
DROP POLICY IF EXISTS jusoor_ai_tasks_worker_select ON public.jusoor_ai_tasks;
CREATE POLICY jusoor_ai_tasks_worker_select ON public.jusoor_ai_tasks
  FOR SELECT TO jusoor_ai_task_worker USING (true);
DROP POLICY IF EXISTS jusoor_ai_tasks_worker_update ON public.jusoor_ai_tasks;
CREATE POLICY jusoor_ai_tasks_worker_update ON public.jusoor_ai_tasks
  FOR UPDATE TO jusoor_ai_task_worker USING (true)
  WITH CHECK (status IN ('queued','leased','succeeded','retry_wait','dead_letter','cancelled'));
DROP POLICY IF EXISTS jusoor_ai_task_events_producer_insert ON public.jusoor_ai_task_events;
CREATE POLICY jusoor_ai_task_events_producer_insert ON public.jusoor_ai_task_events
  FOR INSERT TO jusoor_ai_task_producer WITH CHECK (event_type='enqueued');
DROP POLICY IF EXISTS jusoor_ai_task_events_worker_insert ON public.jusoor_ai_task_events;
CREATE POLICY jusoor_ai_task_events_worker_insert ON public.jusoor_ai_task_events
  FOR INSERT TO jusoor_ai_task_worker WITH CHECK (event_type <> 'enqueued');
COMMIT;
