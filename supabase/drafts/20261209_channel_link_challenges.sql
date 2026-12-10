-- DRAFT ONLY. Do not apply to the current/live Supabase project.
-- Requires 20261209_identity_store_schema.sql to have been reviewed and applied
-- first in a disposable isolated PostgreSQL/Supabase environment.

BEGIN;

CREATE TABLE IF NOT EXISTS public.channel_link_challenges (
  challenge_hash text PRIMARY KEY CHECK (challenge_hash ~ '^[0-9a-f]{64}$'),
  organization_id uuid NOT NULL,
  user_id uuid NOT NULL,
  platform text NOT NULL CHECK (platform IN ('telegram', 'http_bot')),
  bot_ref text NOT NULL CHECK (length(bot_ref) BETWEEN 3 AND 120),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
  consumed_at timestamptz,
  CONSTRAINT channel_link_challenge_membership_fk
    FOREIGN KEY (organization_id, user_id)
    REFERENCES public.organization_memberships (organization_id, user_id)
    ON DELETE RESTRICT,
  CONSTRAINT channel_link_challenge_expiry CHECK (expires_at > created_at),
  CONSTRAINT channel_link_challenge_consumed_attempt CHECK (
    consumed_at IS NULL OR attempts >= 1
  )
);

CREATE INDEX IF NOT EXISTS channel_link_challenges_expiry_idx
  ON public.channel_link_challenges (expires_at)
  WHERE consumed_at IS NULL;

ALTER TABLE public.channel_link_challenges ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.channel_link_challenges FORCE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.channel_link_challenges
  FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT, UPDATE ON TABLE public.channel_link_challenges
  TO jusoor_identity_writer;

COMMIT;

-- Writer role is NOLOGIN/BYPASSRLS and must be granted only to a dedicated
-- server-side login after review. Never grant it to browser roles or agents.
-- Challenge plaintext is never persisted; challenge_hash is HMAC-SHA256
-- using a server-only pepper. Retain consumed/expired rows only as long as
-- required for abuse investigation, then delete under a reviewed retention job.
