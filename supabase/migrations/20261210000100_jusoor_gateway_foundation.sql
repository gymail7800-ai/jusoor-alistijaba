-- Jusoor V3 isolated gateway baseline.
-- Reconciles the jusoor-dev schema into a tracked Supabase migration.
-- No users, organizations, beneficiary records, secrets, or external effects are created.
-- Server roles are NOLOGIN and BYPASSRLS; grants are deliberately narrow.

BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_identity_writer') THEN
    CREATE ROLE jusoor_identity_writer NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_identity_reader') THEN
    CREATE ROLE jusoor_identity_reader NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_approval_service') THEN
    CREATE ROLE jusoor_approval_service NOLOGIN BYPASSRLS;
  END IF;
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

CREATE TABLE IF NOT EXISTS public.organizations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 2 AND 160),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','archived')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.organization_memberships (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  role text NOT NULL CHECK (role IN ('system_admin','field_agent','reviewer','donor','procurement_officer','delivery_officer','independent_auditor')),
  status text NOT NULL DEFAULT 'invited' CHECK (status IN ('invited','active','suspended','revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  approved_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  approved_at timestamptz,
  CONSTRAINT organization_memberships_org_user_unique UNIQUE (organization_id,user_id),
  CONSTRAINT organization_memberships_approval_consistent CHECK (status <> 'active' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS public.channel_bindings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL,
  user_id uuid NOT NULL,
  platform text NOT NULL CHECK (platform IN ('telegram','web','http_bot')),
  bot_ref text NOT NULL CHECK (length(bot_ref) BETWEEN 3 AND 120),
  actor_ref_hash text NOT NULL CHECK (actor_ref_hash ~ '^[0-9a-f]{64}$'),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active','revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  activated_at timestamptz,
  activated_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  revoked_at timestamptz,
  CONSTRAINT channel_bindings_membership_fk FOREIGN KEY (organization_id,user_id)
    REFERENCES public.organization_memberships (organization_id,user_id) ON DELETE RESTRICT,
  CONSTRAINT channel_bindings_platform_bot_actor_unique UNIQUE (platform,bot_ref,actor_ref_hash),
  CONSTRAINT channel_bindings_activation_consistent CHECK (status <> 'active' OR (activated_at IS NOT NULL AND activated_by IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS public.identity_lifecycle_audit (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_ref text NOT NULL UNIQUE CHECK (length(event_ref) BETWEEN 3 AND 120),
  action text NOT NULL CHECK (action IN ('membership_invited','membership_activated','membership_suspended','membership_revoked','channel_binding_requested','channel_binding_activated','channel_binding_revoked','channel_session_revoked')),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  actor_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  target_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  resource_ref text NOT NULL CHECK (length(resource_ref) BETWEEN 3 AND 120),
  occurred_at timestamptz NOT NULL,
  reason_code text CHECK (reason_code IS NULL OR reason_code IN ('access_review','user_request','role_change','security_concern','administrative_cleanup')),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.gateway_approval_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  requester_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  approver_user_id uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  action text NOT NULL CHECK (action IN ('submit_for_verification','verify_gap','approve_publication','submit_funding_pledge','submit_supplier_offer','compare_supplier_offers','record_delivery_evidence','submit_delivery_for_review','manage_members','manage_system_settings')),
  record_ref text CHECK (record_ref IS NULL OR length(record_ref) BETWEEN 3 AND 120),
  intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','expired','consumed','revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  approved_at timestamptz,
  consumed_at timestamptz,
  CONSTRAINT gateway_approval_expiry CHECK (expires_at > created_at),
  CONSTRAINT gateway_approval_approver_consistency CHECK ((status IN ('approved','consumed') AND approver_user_id IS NOT NULL AND approved_at IS NOT NULL) OR status NOT IN ('approved','consumed')),
  CONSTRAINT gateway_approval_consumption_consistency CHECK ((status='consumed' AND consumed_at IS NOT NULL) OR (status<>'consumed' AND consumed_at IS NULL)),
  CONSTRAINT gateway_approval_no_self_approval CHECK (approver_user_id IS NULL OR approver_user_id <> requester_user_id)
);

CREATE TABLE IF NOT EXISTS public.gateway_approval_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  approval_id uuid NOT NULL REFERENCES public.gateway_approval_requests(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  actor_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN ('requested','approved','rejected','expired','consumed','revoked')),
  occurred_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.gateway_execution_outbox (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  approval_id uuid NOT NULL UNIQUE REFERENCES public.gateway_approval_requests(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  requester_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  action text NOT NULL CHECK (action IN ('submit_for_verification','verify_gap','approve_publication','submit_funding_pledge','submit_supplier_offer','compare_supplier_offers','record_delivery_evidence','submit_delivery_for_review','manage_members','manage_system_settings')),
  record_ref text CHECK (record_ref IS NULL OR length(record_ref) BETWEEN 3 AND 120),
  intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
  idempotency_key text NOT NULL UNIQUE CHECK (length(idempotency_key) BETWEEN 8 AND 160),
  status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','processing','succeeded','failed','unknown')),
  attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count BETWEEN 0 AND 1000),
  lease_token uuid,
  lease_expires_at timestamptz,
  result_ref text CHECK (result_ref IS NULL OR length(result_ref) <= 160),
  error_code text CHECK (error_code IS NULL OR error_code ~ '^[a-z0-9_]{1,64}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CONSTRAINT gateway_execution_lease_consistency CHECK ((status='processing' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR (status<>'processing' AND lease_token IS NULL AND lease_expires_at IS NULL)),
  CONSTRAINT gateway_execution_result_consistency CHECK ((status IN ('succeeded','failed','unknown') AND finished_at IS NOT NULL) OR (status IN ('queued','processing') AND finished_at IS NULL))
);

CREATE TABLE IF NOT EXISTS public.gateway_execution_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  execution_id uuid NOT NULL REFERENCES public.gateway_execution_outbox(id) ON DELETE RESTRICT,
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN ('queued','claimed','succeeded','failed','unknown','reconciled_succeeded','reconciled_failed')),
  occurred_at timestamptz NOT NULL,
  attempt_number integer NOT NULL CHECK (attempt_number >= 0),
  error_code text CHECK (error_code IS NULL OR error_code ~ '^[a-z0-9_]{1,64}$')
);

CREATE INDEX IF NOT EXISTS organizations_status_idx ON public.organizations (status,created_at DESC);
CREATE INDEX IF NOT EXISTS organization_memberships_user_status_idx ON public.organization_memberships (user_id,status);
CREATE INDEX IF NOT EXISTS organization_memberships_org_status_role_idx ON public.organization_memberships (organization_id,status,role);
CREATE INDEX IF NOT EXISTS channel_bindings_membership_status_idx ON public.channel_bindings (organization_id,user_id,status);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_org_time_idx ON public.identity_lifecycle_audit (organization_id,occurred_at DESC);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_resource_idx ON public.identity_lifecycle_audit (resource_ref);
CREATE INDEX IF NOT EXISTS gateway_approval_pending_idx ON public.gateway_approval_requests (organization_id,status,expires_at);
CREATE INDEX IF NOT EXISTS gateway_approval_requester_idx ON public.gateway_approval_requests (organization_id,requester_user_id,action,record_ref,status);
CREATE INDEX IF NOT EXISTS gateway_approval_events_org_time_idx ON public.gateway_approval_events (organization_id,occurred_at DESC);
CREATE INDEX IF NOT EXISTS gateway_approval_events_request_idx ON public.gateway_approval_events (approval_id,occurred_at);
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_queue_idx ON public.gateway_execution_outbox (created_at,id) WHERE status='queued';
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_org_idx ON public.gateway_execution_outbox (organization_id,created_at DESC);
CREATE INDEX IF NOT EXISTS gateway_execution_events_execution_idx ON public.gateway_execution_events (execution_id,occurred_at,id);
CREATE INDEX IF NOT EXISTS channel_bindings_activated_by_idx ON public.channel_bindings (activated_by);
CREATE INDEX IF NOT EXISTS gateway_approval_events_actor_user_idx ON public.gateway_approval_events (actor_user_id);
CREATE INDEX IF NOT EXISTS gateway_approval_requests_approver_user_idx ON public.gateway_approval_requests (approver_user_id);
CREATE INDEX IF NOT EXISTS gateway_approval_requests_requester_user_idx ON public.gateway_approval_requests (requester_user_id);
CREATE INDEX IF NOT EXISTS gateway_execution_events_organization_idx ON public.gateway_execution_events (organization_id);
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_requester_user_idx ON public.gateway_execution_outbox (requester_user_id);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_actor_user_idx ON public.identity_lifecycle_audit (actor_user_id);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_target_user_idx ON public.identity_lifecycle_audit (target_user_id);
CREATE INDEX IF NOT EXISTS organization_memberships_approved_by_idx ON public.organization_memberships (approved_by);
CREATE INDEX IF NOT EXISTS organization_memberships_created_by_idx ON public.organization_memberships (created_by);

ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY;
ALTER TABLE public.organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organization_memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE public.channel_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.channel_bindings FORCE ROW LEVEL SECURITY;
ALTER TABLE public.identity_lifecycle_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.identity_lifecycle_audit FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_requests FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_approval_events FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_outbox FORCE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_execution_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.organizations, public.organization_memberships,
  public.channel_bindings, public.identity_lifecycle_audit,
  public.gateway_approval_requests, public.gateway_approval_events,
  public.gateway_execution_outbox, public.gateway_execution_events
FROM PUBLIC, anon, authenticated, service_role;

GRANT SELECT, INSERT, UPDATE ON TABLE public.organization_memberships TO jusoor_identity_writer;
GRANT SELECT, INSERT, UPDATE ON TABLE public.channel_bindings TO jusoor_identity_writer;
GRANT SELECT, INSERT ON TABLE public.identity_lifecycle_audit TO jusoor_identity_writer;
GRANT SELECT ON TABLE public.organization_memberships TO jusoor_identity_reader;
GRANT SELECT ON TABLE public.channel_bindings TO jusoor_identity_reader;

GRANT SELECT (organization_id,user_id,role,status) ON TABLE public.organization_memberships TO jusoor_approval_service;
GRANT UPDATE (id) ON TABLE public.organization_memberships TO jusoor_approval_service;
GRANT SELECT (id,organization_id,requester_user_id,approver_user_id,action,record_ref,intent_digest,status,created_at,expires_at,approved_at,consumed_at) ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT INSERT (organization_id,requester_user_id,action,record_ref,intent_digest,status,created_at,expires_at) ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT UPDATE (status,approver_user_id,approved_at,consumed_at) ON TABLE public.gateway_approval_requests TO jusoor_approval_service;
GRANT INSERT ON TABLE public.gateway_approval_events TO jusoor_approval_service;

GRANT SELECT (id,approval_id,status,idempotency_key) ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT INSERT (approval_id,organization_id,requester_user_id,action,record_ref,intent_digest,idempotency_key,status) ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT INSERT ON TABLE public.gateway_execution_events TO jusoor_approval_service;

GRANT SELECT (id,organization_id,requester_user_id,status) ON TABLE public.gateway_execution_outbox TO jusoor_execution_reader;
GRANT SELECT (organization_id,user_id,role,status) ON TABLE public.organization_memberships TO jusoor_execution_authorizer;
GRANT SELECT (id,organization_id,requester_user_id,approver_user_id,action,record_ref,intent_digest,status) ON TABLE public.gateway_approval_requests TO jusoor_execution_authorizer;

GRANT SELECT (id,approval_id,organization_id,requester_user_id,action,record_ref,intent_digest,idempotency_key,status,attempt_count,lease_token,result_ref,error_code,lease_expires_at,created_at) ON TABLE public.gateway_execution_outbox TO jusoor_execution_worker;
GRANT UPDATE (status,attempt_count,lease_token,lease_expires_at,result_ref,error_code,updated_at,finished_at) ON TABLE public.gateway_execution_outbox TO jusoor_execution_worker;
GRANT INSERT ON TABLE public.gateway_execution_events TO jusoor_execution_worker;
GRANT SELECT (id,execution_id,organization_id,event_type,occurred_at,attempt_number,error_code) ON TABLE public.gateway_execution_events TO jusoor_execution_worker;

COMMIT;
