-- Durable internal AI task queue, separate from the approval-gated external execution outbox.
-- Development migration only. Do not apply to any Supabase project without separate approval.
-- Payloads must contain synthetic data or opaque references, never beneficiary PII/secrets.

BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_ai_task_producer') THEN
    CREATE ROLE jusoor_ai_task_producer NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_ai_task_worker') THEN
    CREATE ROLE jusoor_ai_task_worker NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS public.jusoor_ai_tasks (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  task_type text NOT NULL CHECK (task_type ~ '^[a-z][a-z0-9_.-]{1,79}$'),
  idempotency_key text NOT NULL UNIQUE CHECK (length(idempotency_key) BETWEEN 8 AND 180),
  payload jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(payload) = 'object' AND octet_length(payload::text) <= 32768),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued','leased','succeeded','retry_wait','dead_letter','cancelled')),
  attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0 AND attempt_count <= 1000),
  max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 20),
  available_at timestamptz NOT NULL DEFAULT now(),
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 120),
  lease_token uuid,
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code ~ '^[a-z0-9_]{1,64}$'),
  result_ref text CHECK (result_ref IS NULL OR length(result_ref) <= 180),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CONSTRAINT jusoor_ai_tasks_lease_consistent CHECK (
    (status = 'leased' AND lease_owner IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'leased' AND lease_owner IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL)
  ),
  CONSTRAINT jusoor_ai_tasks_terminal_consistent CHECK (
    (status IN ('succeeded','dead_letter','cancelled') AND finished_at IS NOT NULL)
    OR (status IN ('queued','leased','retry_wait') AND finished_at IS NULL)
  ),
  CONSTRAINT jusoor_ai_tasks_attempt_limit CHECK (attempt_count <= max_attempts)
);

CREATE TABLE IF NOT EXISTS public.jusoor_ai_task_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  task_id uuid NOT NULL REFERENCES public.jusoor_ai_tasks(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN (
    'enqueued','leased','lease_expired','retry_scheduled','succeeded','dead_lettered','cancelled'
  )),
  attempt_number integer NOT NULL CHECK (attempt_number >= 0),
  occurred_at timestamptz NOT NULL DEFAULT now(),
  worker_ref text CHECK (worker_ref IS NULL OR length(worker_ref) <= 120),
  error_code text CHECK (error_code IS NULL OR error_code ~ '^[a-z0-9_]{1,64}$')
);

CREATE INDEX IF NOT EXISTS jusoor_ai_tasks_ready_idx
  ON public.jusoor_ai_tasks (available_at, created_at, id)
  WHERE status IN ('queued','retry_wait');
CREATE INDEX IF NOT EXISTS jusoor_ai_tasks_expired_lease_idx
  ON public.jusoor_ai_tasks (lease_expires_at, id)
  WHERE status = 'leased';
CREATE INDEX IF NOT EXISTS jusoor_ai_task_events_task_idx
  ON public.jusoor_ai_task_events (task_id, occurred_at, id);

ALTER TABLE public.jusoor_ai_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.jusoor_ai_tasks FORCE ROW LEVEL SECURITY;
ALTER TABLE public.jusoor_ai_task_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.jusoor_ai_task_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.jusoor_ai_tasks, public.jusoor_ai_task_events
  FROM PUBLIC, anon, authenticated, service_role;

-- Producers can enqueue work and inspect only the minimal idempotency outcome.
GRANT INSERT (task_type, idempotency_key, payload, available_at, max_attempts)
  ON public.jusoor_ai_tasks TO jusoor_ai_task_producer;
GRANT SELECT (id, idempotency_key, status, created_at)
  ON public.jusoor_ai_tasks TO jusoor_ai_task_producer;
GRANT INSERT ON public.jusoor_ai_task_events TO jusoor_ai_task_producer;

-- Workers can claim/read task payloads and update only lifecycle/lease/result fields.
GRANT SELECT ON public.jusoor_ai_tasks TO jusoor_ai_task_worker;
GRANT UPDATE (status, attempt_count, available_at, lease_owner, lease_token,
  lease_expires_at, last_error_code, result_ref, updated_at, finished_at)
  ON public.jusoor_ai_tasks TO jusoor_ai_task_worker;
GRANT INSERT ON public.jusoor_ai_task_events TO jusoor_ai_task_worker;

-- Events are append-only for both service roles; no UPDATE or DELETE is granted.
GRANT USAGE, SELECT ON SEQUENCE public.jusoor_ai_task_events_id_seq
  TO jusoor_ai_task_producer, jusoor_ai_task_worker;

COMMIT;
