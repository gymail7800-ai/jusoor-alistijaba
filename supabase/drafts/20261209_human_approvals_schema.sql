-- DRAFT ONLY. NOT A SUPABASE MIGRATION. Apply only to a reviewed,
-- isolated disposable Supabase/PostgreSQL environment after schema review.
BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_approval_service') THEN
    CREATE ROLE jusoor_approval_service NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS public.gateway_approval_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  requester_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  approver_user_id uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  action text NOT NULL CHECK (action IN (
    'submit_for_verification', 'verify_gap', 'approve_publication',
    'submit_funding_pledge', 'submit_supplier_offer', 'compare_supplier_offers',
    'record_delivery_evidence', 'submit_delivery_for_review',
    'manage_members', 'manage_system_settings'
  )),
  record_ref text CHECK (record_ref IS NULL OR length(record_ref) BETWEEN 3 AND 120),
  -- HMAC-SHA256 of requester + org + action + record + exact message intent.
  -- Never store message text or other request payload here.
  intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'consumed', 'revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  approved_at timestamptz,
  consumed_at timestamptz,
  CONSTRAINT gateway_approval_expiry CHECK (expires_at > created_at),
  CONSTRAINT gateway_approval_approver_consistency CHECK (
    (status IN ('approved', 'consumed') AND approver_user_id IS NOT NULL AND approved_at IS NOT NULL)
    OR status NOT IN ('approved', 'consumed')
  ),
  CONSTRAINT gateway_approval_consumption_consistency CHECK (
    (status = 'consumed' AND consumed_at IS NOT NULL)
    OR (status <> 'consumed' AND consumed_at IS NULL)
  ),
  CONSTRAINT gateway_approval_no_self_approval CHECK (
    approver_user_id IS NULL OR approver_user_id <> requester_user_id
  )
);

CREATE INDEX IF NOT EXISTS gateway_approval_pending_idx
  ON public.gateway_approval_requests (organization_id, status, expires_at);
CREATE INDEX IF NOT EXISTS gateway_approval_requester_idx
  ON public.gateway_approval_requests
     (organization_id, requester_user_id, action, record_ref, status);

CREATE TABLE IF NOT EXISTS public.gateway_approval_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  approval_id uuid NOT NULL REFERENCES public.gateway_approval_requests(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  actor_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN (
    'requested', 'approved', 'rejected', 'expired', 'consumed', 'revoked'
  )),
  occurred_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS gateway_approval_events_org_time_idx
  ON public.gateway_approval_events (organization_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS gateway_approval_events_request_idx
  ON public.gateway_approval_events (approval_id, occurred_at);

ALTER TABLE public.gateway_approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_requests FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.gateway_approval_requests
  FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON TABLE public.gateway_approval_events
  FROM PUBLIC, anon, authenticated, service_role;

-- Dedicated server-only approval adapter. It can read active memberships and
-- lock membership rows using UPDATE(id) only. It cannot change membership data.
GRANT SELECT (organization_id, user_id, role, status)
  ON TABLE public.organization_memberships TO jusoor_approval_service;
GRANT UPDATE (id) ON TABLE public.organization_memberships TO jusoor_approval_service;
GRANT SELECT (id, organization_id, requester_user_id, approver_user_id,
              action, record_ref, intent_digest, status, created_at,
              expires_at, approved_at, consumed_at)
  ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT INSERT (organization_id, requester_user_id, action, record_ref,
              intent_digest, status, created_at, expires_at)
  ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT UPDATE (status, approver_user_id, approved_at, consumed_at)
  ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT INSERT ON TABLE public.gateway_approval_events TO jusoor_approval_service;

COMMIT;

-- SECURITY NOTES:
-- * NOLOGIN/BYPASSRLS role: grant only to a reviewed server-side login, never
--   to browser, anon, authenticated, service_role, agents, or channel adapters.
-- * The approval adapter must re-check both memberships and roles under locks.
-- * Approval is bound to the exact HMAC digest and is consumed once atomically.
-- * Events are append-only; no UPDATE/DELETE grant is given on event rows.
-- * This file has not been applied to any live Supabase project.
