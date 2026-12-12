-- Allow the dedicated producer role to read only the generated task identifier
-- needed by INSERT ... RETURNING and idempotency lookup. No API role is granted.
BEGIN;
GRANT SELECT (id) ON public.jusoor_ai_tasks TO jusoor_ai_task_producer;
COMMIT;
