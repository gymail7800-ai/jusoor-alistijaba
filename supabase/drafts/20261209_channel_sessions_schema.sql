-- DRAFT ONLY. NOT A SUPABASE MIGRATION. NEVER APPLY TO THE CURRENT PROJECT.
-- Durable per-channel sessions. Apply only to an ephemeral PostgreSQL test DB
-- or a separately reviewed isolated Supabase project.

BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_channel_session') THEN
    CREATE ROLE jusoor_channel_session NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS public.channel_sessions (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL,
  user_id uuid NOT NULL,
  binding_id uuid NOT NULL REFERENCES public.channel_bindings(id) ON DELETE RESTRICT,
  platform text NOT NULL CHECK (platform IN ('telegram', 'web', 'http_bot')),
  bot_ref text NOT NULL CHECK (length(bot_ref) BETWEEN 3 AND 120),
  -- HMAC-SHA256 of the upstream channel session ID; never store raw value.
  upstream_session_hash text NOT NULL CHECK (upstream_session_hash ~ '^[0-9a-f]{64}$'),
  status text NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'expired', 'revoked')),
  created_at timestamptz NOT NULL,
  last_activity_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  idle_expires_at timestamptz NOT NULL,
  revoked_at timestamptz,
  CONSTRAINT channel_sessions_membership_fk
    FOREIGN KEY (organization_id, user_id)
    REFERENCES public.organization_memberships(organization_id, user_id)
    ON DELETE RESTRICT,
  CONSTRAINT channel_sessions_scope_consistent CHECK (
    expires_at > created_at
    AND idle_expires_at > created_at
    AND last_activity_at >= created_at
    AND idle_expires_at <= expires_at
  ),
  CONSTRAINT channel_sessions_revocation_consistent CHECK (
    (status = 'revoked' AND revoked_at IS NOT NULL)
    OR (status <> 'revoked' AND revoked_at IS NULL)
  ),
  CONSTRAINT channel_sessions_channel_scope_unique
    UNIQUE (binding_id, upstream_session_hash)
);

CREATE INDEX IF NOT EXISTS channel_sessions_binding_status_idx
  ON public.channel_sessions(binding_id, status, expires_at);
CREATE INDEX IF NOT EXISTS channel_sessions_member_status_idx
  ON public.channel_sessions(organization_id, user_id, status);

ALTER TABLE public.channel_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.channel_sessions FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.channel_sessions
  FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON TABLE public.organization_memberships,
  public.channel_bindings TO jusoor_channel_session;
-- PostgreSQL requires an UPDATE privilege for SELECT ... FOR UPDATE.
-- Grant only the immutable primary-key columns; the session adapter never writes
-- to membership or binding rows.
GRANT UPDATE (id) ON TABLE public.organization_memberships,
  public.channel_bindings TO jusoor_channel_session;
GRANT SELECT, INSERT, UPDATE ON TABLE public.channel_sessions
  TO jusoor_channel_session;
GRANT INSERT ON TABLE public.identity_lifecycle_audit
  TO jusoor_channel_session;

COMMIT;

-- SECURITY CONTRACT:
-- 1. Role is NOLOGIN/BYPASSRLS and server-only; never grant to browser roles,
--    service_role, agents, or general application logins.
-- 2. Dedicated connection must SET ROLE jusoor_channel_session.
-- 3. Upstream session identifiers are HMACed before persistence.
-- 4. Every event rechecks active binding and active membership before session
--    creation/touch. An inactive membership revokes existing sessions for that
--    binding. Revoked/expired sessions are never reactivated by a later message.
-- 5. Absolute lifetime and idle lifetime are enforced by database transaction.
-- 6. UPDATE(id) on the two identity tables exists solely to permit row locks;
--    no status, role, actor hash, or organization columns are writable.
-- 6. This draft is not in supabase/migrations and has not been applied anywhere.
