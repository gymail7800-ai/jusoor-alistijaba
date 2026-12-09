-- DRAFT ONLY. NOT A SUPABASE MIGRATION. DO NOT APPLY TO THE CURRENT PROJECT.
-- Dedicated durable inbox for signed LangBot inbound events.
-- Apply only to a disposable PostgreSQL test database or separately reviewed
-- isolated Supabase project after privilege and retention review.

BEGIN;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_langbot_ingress') THEN
    CREATE ROLE jusoor_langbot_ingress NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jusoor_langbot_worker') THEN
    CREATE ROLE jusoor_langbot_worker NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS public.langbot_inbound_events (
  event_id text PRIMARY KEY CHECK (event_id ~ '^[0-9a-f]{64}$'),
  platform text NOT NULL CHECK (platform = 'http_bot'),
  bot_ref text NOT NULL CHECK (length(bot_ref) BETWEEN 3 AND 120),
  actor_ref_hash text NOT NULL CHECK (actor_ref_hash ~ '^[0-9a-f]{64}$'),
  session_id_hash text NOT NULL CHECK (session_id_hash ~ '^[0-9a-f]{64} text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id_hash,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id_hash,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id_hash,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id_hash,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
),
  session_type text NOT NULL CHECK (session_type IN ('person', 'group')),
  message_text text NOT NULL CHECK (length(message_text) BETWEEN 1 AND 1000),
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued', 'processing', 'processed', 'failed')),
  received_at timestamptz NOT NULL DEFAULT now(),
  attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 20),
  processed_at timestamptz,
  lease_owner text CHECK (lease_owner IS NULL OR length(lease_owner) BETWEEN 1 AND 100),
  lease_expires_at timestamptz,
  last_error_code text CHECK (last_error_code IS NULL OR last_error_code IN (
    'worker_unavailable', 'invalid_event', 'authorization_denied',
    'processing_timeout', 'upstream_unavailable'
  )),
  CONSTRAINT langbot_event_processing_consistent CHECK (
    (status <> 'processed') OR processed_at IS NOT NULL
  ),
  CONSTRAINT langbot_event_lease_consistent CHECK (
    (status = 'processing' AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)
    OR (status <> 'processing' AND lease_owner IS NULL AND lease_expires_at IS NULL)
  )
);

CREATE INDEX IF NOT EXISTS langbot_inbound_queue_idx
  ON public.langbot_inbound_events (status, received_at)
  WHERE status IN ('queued', 'failed');

ALTER TABLE public.langbot_inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.langbot_inbound_events FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.langbot_inbound_events
  FROM PUBLIC, anon, authenticated, service_role;
GRANT INSERT ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;
-- PostgreSQL requires SELECT on the conflict target for ON CONFLICT DO NOTHING.
GRANT SELECT (event_id) ON TABLE public.langbot_inbound_events TO jusoor_langbot_ingress;

-- Worker can read only the event envelope and update only lifecycle columns.
GRANT SELECT (event_id, platform, bot_ref, actor_ref_hash, session_id,
              session_type, message_text, status, attempts, received_at,
              lease_expires_at, lease_owner)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;
GRANT UPDATE (status, attempts, processed_at, last_error_code,
              lease_owner, lease_expires_at)
  ON TABLE public.langbot_inbound_events TO jusoor_langbot_worker;

COMMIT;

-- REVIEW NOTES:
-- 1. The ingress role is NOLOGIN and BYPASSRLS; it is privileged but receives
--    INSERT only. Grant it only to a dedicated trusted server login. Never
--    grant it to anon/authenticated, service_role, browser code, or AI agents.
-- 2. The worker role is NOLOGIN/BYPASSRLS and has column-scoped SELECT/UPDATE
--    only. Grant it only to a dedicated server login. It has no INSERT/DELETE
--    or access to other tables. The worker uses leases and bounded attempts.
-- 3. Message text may contain personal information. Use encryption at rest,
--    strict retention/deletion schedules, restricted operators, and never log
--    payloads. Prefer moving sensitive payloads to a separately encrypted store.
-- 4. The schema stores only an HMAC actor digest, never the raw sender ID.
-- 5. This draft is not a migration and has not been applied to any live database.
