-- DRAFT ONLY. NOT A SUPABASE MIGRATION.
-- Apply only after the channel-link, channel-session, approval, and outbox drafts
-- have been reviewed and loaded into an isolated PostgreSQL test database.
-- Existing queued rows remain NULL and MUST be denied by any worker until they
-- are explicitly retired/reconciled. Never infer their originating session.
BEGIN;

ALTER TABLE public.gateway_execution_outbox
  ADD COLUMN IF NOT EXISTS channel_binding_id uuid,
  ADD COLUMN IF NOT EXISTS channel_session_id uuid;

DO $constraints$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.gateway_execution_outbox'::regclass
      AND conname = 'gateway_execution_outbox_channel_binding_fk'
  ) THEN
    ALTER TABLE public.gateway_execution_outbox
      ADD CONSTRAINT gateway_execution_outbox_channel_binding_fk
      FOREIGN KEY (channel_binding_id)
      REFERENCES public.channel_bindings(id) ON DELETE RESTRICT;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.gateway_execution_outbox'::regclass
      AND conname = 'gateway_execution_outbox_channel_session_fk'
  ) THEN
    ALTER TABLE public.gateway_execution_outbox
      ADD CONSTRAINT gateway_execution_outbox_channel_session_fk
      FOREIGN KEY (channel_session_id)
      REFERENCES public.channel_sessions(id) ON DELETE RESTRICT;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.gateway_execution_outbox'::regclass
      AND conname = 'gateway_execution_outbox_channel_refs_pair'
  ) THEN
    ALTER TABLE public.gateway_execution_outbox
      ADD CONSTRAINT gateway_execution_outbox_channel_refs_pair
      CHECK (
        (channel_binding_id IS NULL AND channel_session_id IS NULL)
        OR (channel_binding_id IS NOT NULL AND channel_session_id IS NOT NULL)
      );
  END IF;
END
$constraints$;

CREATE INDEX IF NOT EXISTS gateway_execution_outbox_channel_binding_idx
  ON public.gateway_execution_outbox(channel_binding_id);
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_channel_session_idx
  ON public.gateway_execution_outbox(channel_session_id);

-- Extend the existing role grants only for the new reference columns.
GRANT INSERT (channel_binding_id, channel_session_id)
  ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT SELECT (channel_binding_id, channel_session_id)
  ON TABLE public.gateway_execution_outbox TO jusoor_approval_service;
GRANT SELECT (channel_binding_id, channel_session_id)
  ON TABLE public.gateway_execution_outbox TO jusoor_execution_worker;

-- Approval enqueue validates the verified session under row locks before
-- consuming the approval. It receives read-only access to the exact scope fields.
GRANT SELECT (id, organization_id, user_id, status, platform, bot_ref)
  ON TABLE public.channel_bindings TO jusoor_approval_service;
GRANT SELECT (id, organization_id, user_id, binding_id, status, platform,
              bot_ref, expires_at, idle_expires_at)
  ON TABLE public.channel_sessions TO jusoor_approval_service;

-- PostgreSQL requires UPDATE privilege for SELECT ... FOR UPDATE row locks.
-- The adapter locks these rows but never updates identity/binding/session columns.
GRANT UPDATE (id) ON TABLE public.channel_bindings, public.channel_sessions
  TO jusoor_approval_service;

-- The worker authorizer can inspect only the status/scope fields required to
-- validate the exact channel binding and session. It receives no write rights.
GRANT SELECT (id, organization_id, user_id, status)
  ON TABLE public.channel_bindings TO jusoor_execution_authorizer;
GRANT SELECT (id, organization_id, user_id, binding_id, status,
              expires_at, idle_expires_at)
  ON TABLE public.channel_sessions TO jusoor_execution_authorizer;

-- The enqueue adapter must populate BOTH references from an AuthorizedChannelSession
-- obtained from trusted middleware. Never accept either identifier from API input.
-- The worker must reject NULL references and verify:
--   binding.id = outbox.channel_binding_id
--   session.id = outbox.channel_session_id
--   session.binding_id = binding.id
--   both records match outbox.organization_id and outbox.requester_user_id
--   binding.status = 'active', session.status = 'active'
--   now() < session.expires_at AND now() < session.idle_expires_at
-- This draft deliberately does not enable or alter any live worker or database.
COMMIT;
