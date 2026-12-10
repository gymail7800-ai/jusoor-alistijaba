-- DRAFT ONLY. Isolated Jusoor V3 foundation schema.
-- Intended only for the empty, separately approved jusoor-dev project.
-- No production data, Auth users, organization rows, or client grants are created.
-- Review before applying to any other environment.

BEGIN;

CREATE TABLE IF NOT EXISTS public.organizations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 2 AND 160),
  status text NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'suspended', 'archived')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS organizations_status_idx
  ON public.organizations (status, created_at DESC);

-- No browser or Data API access. Server access must be introduced separately
-- with a reviewed, narrow adapter and explicit grants.
ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.organizations
  FROM PUBLIC, anon, authenticated, service_role;

COMMIT;

-- NOTES:
-- 1. The table is intentionally empty; create no default organization or users.
-- 2. updated_at is application-managed until a reviewed trigger is introduced.
-- 3. No permissive RLS policies are defined.
-- 4. This file is a draft, not a production migration.
