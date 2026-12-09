-- DRAFT ONLY. NOT A SUPABASE MIGRATION. DO NOT APPLY TO THE CURRENT PROJECT.
-- Target: isolated disposable/test Supabase project only, after schema review.
-- This draft creates identity membership and channel-binding storage contracts.
-- It does not backfill legacy app_users or grant browser access.

BEGIN;

-- Preconditions: public.organizations(id) and auth.users(id) exist and use UUID.
-- Stop rather than guessing if the existing organizations schema differs.
DO $preflight$
BEGIN
  IF to_regclass('public.organizations') IS NULL THEN
    RAISE EXCEPTION 'Missing public.organizations; review target schema first';
  END IF;
  IF to_regclass('auth.users') IS NULL THEN
    RAISE EXCEPTION 'Missing auth.users; Supabase Auth is required';
  END IF;
END
$preflight$;

CREATE TABLE IF NOT EXISTS public.organization_memberships (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  role text NOT NULL CHECK (role IN (
    'system_admin', 'field_agent', 'reviewer', 'donor',
    'procurement_officer', 'delivery_officer', 'independent_auditor'
  )),
  status text NOT NULL DEFAULT 'invited'
    CHECK (status IN ('invited', 'active', 'suspended', 'revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  approved_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  approved_at timestamptz,
  CONSTRAINT organization_memberships_org_user_unique
    UNIQUE (organization_id, user_id),
  CONSTRAINT organization_memberships_approval_consistent
    CHECK (
      (status <> 'active')
      OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS organization_memberships_user_status_idx
  ON public.organization_memberships (user_id, status);
CREATE INDEX IF NOT EXISTS organization_memberships_org_status_role_idx
  ON public.organization_memberships (organization_id, status, role);

CREATE TABLE IF NOT EXISTS public.channel_bindings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL,
  user_id uuid NOT NULL,
  platform text NOT NULL CHECK (platform IN ('telegram', 'web', 'http_bot')),
  -- Stable server-managed bot/account identifier, never taken from message text.
  bot_ref text NOT NULL CHECK (length(bot_ref) BETWEEN 3 AND 120),
  -- HMAC-SHA256 hex digest of the platform actor ID; never store the raw actor ID.
  actor_ref_hash text NOT NULL CHECK (actor_ref_hash ~ '^[0-9a-f]{64}$'),
  status text NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'active', 'revoked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  activated_at timestamptz,
  activated_by uuid REFERENCES auth.users(id) ON DELETE RESTRICT,
  revoked_at timestamptz,
  CONSTRAINT channel_bindings_membership_fk
    FOREIGN KEY (organization_id, user_id)
    REFERENCES public.organization_memberships (organization_id, user_id)
    ON DELETE RESTRICT,
  CONSTRAINT channel_bindings_platform_bot_actor_unique
    UNIQUE (platform, bot_ref, actor_ref_hash),
  CONSTRAINT channel_bindings_activation_consistent
    CHECK (
      (status <> 'active')
      OR (activated_at IS NOT NULL AND activated_by IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS channel_bindings_membership_status_idx
  ON public.channel_bindings (organization_id, user_id, status);

-- Append-only, metadata-only audit trail. Never store channel actor IDs,
-- proof tokens, message text, phone numbers, or free-form personal details.
CREATE TABLE IF NOT EXISTS public.identity_lifecycle_audit (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  event_ref text NOT NULL UNIQUE CHECK (length(event_ref) BETWEEN 3 AND 120),
  action text NOT NULL CHECK (action IN (
    'membership_invited', 'membership_activated',
    'membership_suspended', 'membership_revoked',
    'channel_binding_requested', 'channel_binding_activated',
    'channel_binding_revoked', 'channel_session_revoked'
  )),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  actor_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  target_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
  resource_ref text NOT NULL CHECK (length(resource_ref) BETWEEN 3 AND 120),
  occurred_at timestamptz NOT NULL,
  reason_code text CHECK (reason_code IS NULL OR reason_code IN (
    'access_review', 'user_request', 'role_change',
    'security_concern', 'administrative_cleanup'
  )),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_org_time_idx
  ON public.identity_lifecycle_audit (organization_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_resource_idx
  ON public.identity_lifecycle_audit (resource_ref);

-- A dedicated, non-login, table-scoped writer role. BYPASSRLS is required
-- because these tables use FORCE RLS and the adapter is a trusted server path.
-- The role itself cannot authenticate; deployment must grant it only to a
-- reviewed server-side login role. Never grant it to browser roles.
DO $backend_roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_identity_writer') THEN
    CREATE ROLE jusoor_identity_writer NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_identity_reader') THEN
    CREATE ROLE jusoor_identity_reader NOLOGIN BYPASSRLS;
  END IF;
END
$backend_roles$;

-- Browser roles cannot read, create, change, or revoke identity bindings.
-- The server-side service must use a narrowly scoped, reviewed backend adapter.
ALTER TABLE public.organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organization_memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE public.channel_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.channel_bindings FORCE ROW LEVEL SECURITY;

ALTER TABLE public.identity_lifecycle_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.identity_lifecycle_audit FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.organization_memberships FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON TABLE public.channel_bindings FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON TABLE public.identity_lifecycle_audit FROM PUBLIC, anon, authenticated, service_role;

GRANT SELECT, INSERT, UPDATE ON TABLE public.organization_memberships TO jusoor_identity_writer;
GRANT SELECT, INSERT, UPDATE ON TABLE public.channel_bindings TO jusoor_identity_writer;
GRANT SELECT, INSERT ON TABLE public.identity_lifecycle_audit TO jusoor_identity_writer;

-- Resolver role: read-only access to only the two identity lookup tables.
-- It has no audit access and cannot mutate memberships or channel bindings.
GRANT SELECT ON TABLE public.organization_memberships TO jusoor_identity_reader;
GRANT SELECT ON TABLE public.channel_bindings TO jusoor_identity_reader;

COMMIT;

-- REVIEW NOTES:
-- 1. Keep this file in supabase/drafts/, never supabase/migrations/, until approved.
-- 2. Verify organizations.id type and auth schema on the isolated target first.
-- 3. Both backend roles are NOLOGIN and BYPASSRLS because FORCE RLS is enabled
--    and no user-facing policies exist. They are narrowly table-scoped, but still
--    privileged. Grant each only to a dedicated trusted server login after review.
--    Never grant either role to anon/authenticated or expose credentials to clients.
-- 4. The resolver login must SET ROLE jusoor_identity_reader and must not inherit
--    the writer role. The lifecycle writer login must be separately isolated.
-- 4. Never expose these tables to PostgREST browser clients or accept role/org/user
--    fields from channel payloads.
-- 5. Add audited admin workflows for membership invitation, activation, suspension,
--    channel proof-of-control, revocation, and key rotation before live use.
-- 6. This draft does not add updated_at triggers, audit events, RLS policies for
--    browser access, UI linking, HMAC generation, or any live repository adapter.
