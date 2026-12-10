-- DRAFT ONLY. NOT A SUPABASE MIGRATION. Apply only to a disposable,
-- isolated PostgreSQL test database after reviewing the approval schema.
-- This adds a durable execution outbox; it does not execute business actions.
BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_execution_worker') THEN
    CREATE ROLE jusoor_execution_worker NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_execution_reader') THEN
    CREATE ROLE jusoor_execution_reader NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_execution_authorizer') THEN
    CREATE ROLE jusoor_execution_authorizer NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS public.gateway_execution_outbox (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  approval_id uuid NOT NULL UNIQUE
    REFERENCES public.gateway_approval_requests(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  requester_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  action text NOT NULL CHECK (action IN (
    'submit_for_verification', 'verify_gap', 'approve_publication',
    'submit_funding_pledge', 'submit_supplier_offer', 'compare_supplier_offers',
    'record_delivery_evidence', 'submit_delivery_for_review',
    'manage_members', 'manage_system_settings'
  )),
  record_ref text CHECK (record_ref IS NULL OR length(record_ref) BETWEEN 3 AND 120),
  intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
  -- Stable across all attempts. Downstream handlers MUST honor this key.
  idempotency_key text NOT NULL UNIQUE
    CHECK (length(idempotency_key) BETWEEN 8 AND 160),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'succeeded', 'failed', 'unknown')),
  attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count BETWEEN 0 AND 1000),
  lease_token uuid,
  lease_expires_at timestamptz,
  result_ref text CHECK (result_ref IS NULL OR length(result_ref) <= 160),
  error_code text CHECK (error_code IS NULL OR error_code ~ '^[a-z0-9_]{1,64}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CONSTRAINT gateway_execution_lease_consistency CHECK (
    (status = 'processing' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_token IS NULL AND lease_expires_at IS NULL)
  ),
  CONSTRAINT gateway_execution_result_consistency CHECK (
    (status IN ('succeeded', 'failed', 'unknown') AND finished_at IS NOT NULL)
    OR (status IN ('queued', 'processing') AND finished_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS gateway_execution_outbox_queue_idx
  ON public.gateway_execution_outbox (created_at, id)
  WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_org_idx
  ON public.gateway_execution_outbox (organization_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.gateway_execution_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  execution_id uuid NOT NULL
    REFERENCES public.gateway_execution_outbox(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN (
    'queued', 'claimed', 'succeeded', 'failed', 'unknown',
    'reconciled_succeeded', 'reconciled_failed'
  )),
  occurred_at timestamptz NOT NULL,
  attempt_number integer NOT NULL CHECK (attempt_number >= 0),
  error_code text CHECK (error_code IS NULL OR error_code ~ '^[a-z0-9_]{1,64}$')
);
CREATE INDEX IF NOT EXISTS gateway_execution_events_execution_idx
  ON public.gateway_execution_events (execution_id, occurred_at, id);

ALTER TABLE public.gateway_execution_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_outbox FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.gateway_execution_outbox
  FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON TABLE public.gateway_execution_events
  FROM PUBLIC, anon, authenticated, service_role;

-- Approval adapter inserts the outbox row in the SAME transaction that
-- consumes the approval. It may read only enough to reconcile a retried call.
GRANT SELECT (id, approval_id, status, idempotency_key)
  ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT INSERT (approval_id, organization_id, requester_user_id, action,
              record_ref, intent_digest, idempotency_key, status)
  ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT INSERT ON TABLE public.gateway_execution_events TO jusoor_approval_service;

-- Read-only status adapter can see only the execution owner and current state.
GRANT SELECT (id, organization_id, requester_user_id, status)
  ON TABLE public.gateway_execution_outbox TO jusoor_execution_reader;

-- Authorization guard can re-check the consumed approval and active memberships.
GRANT SELECT (organization_id, user_id, role, status)
  ON TABLE public.organization_memberships TO jusoor_execution_authorizer;
GRANT SELECT (id, organization_id, requester_user_id, approver_user_id,
              action, record_ref, intent_digest, status)
  ON TABLE public.gateway_approval_requests TO jusoor_execution_authorizer;

-- Worker can claim/update lifecycle fields and append metadata events only.
GRANT SELECT (id, approval_id, organization_id, requester_user_id, action,
              record_ref, intent_digest, idempotency_key, status, attempt_count,
              lease_token, result_ref, error_code, lease_expires_at, created_at)
  ON TABLE public.gateway_execution_outbox TO jusoor_execution_worker;
GRANT UPDATE (status, attempt_count, lease_token, lease_expires_at,
              result_ref, error_code, updated_at, finished_at)
  ON TABLE public.gateway_execution_outbox TO jusoor_execution_worker;
GRANT INSERT ON TABLE public.gateway_execution_events TO jusoor_execution_worker;
GRANT SELECT (id, execution_id, organization_id, event_type, occurred_at,
              attempt_number, error_code)
  ON TABLE public.gateway_execution_events TO jusoor_execution_worker;

COMMIT;

-- SAFETY CONTRACT:
-- 1. This is a draft only; do not apply to the current/live Supabase project.
-- 2. Enqueue and approval consumption must be one database transaction.
--    If the outbox insert fails, approval consumption MUST roll back.
-- 3. Claim with FOR UPDATE SKIP LOCKED and a random lease token. Completion
--    updates must match both execution id and lease token.
-- 4. Do not automatically re-dispatch expired processing leases. Move them to
--    'unknown' for reconciliation: the external effect may already have occurred.
-- 5. Every downstream handler must accept idempotency_key and enforce it at the
--    effect boundary. Without downstream idempotency, exactly-once effects
--    cannot be guaranteed across a process/network crash.
-- 6. Do not store message text, beneficiary data, or arbitrary payloads here.
-- 7. Both NOLOGIN/BYPASSRLS roles are privileged. Grant only to dedicated,
--    reviewed server logins; never to browsers, channel adapters, or AI agents.
