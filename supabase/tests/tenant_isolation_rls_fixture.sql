-- SYNTHETIC TEST ONLY. Never apply to any Supabase or production project.
-- Emulates the auth.uid() claim supplied by a validated Supabase JWT.
-- This fixture tests PostgreSQL RLS mechanics, not the live project's policies.

CREATE SCHEMA auth;
CREATE FUNCTION auth.uid()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
  SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid
$$;

CREATE ROLE authenticated NOLOGIN;

CREATE TABLE public.test_memberships (
  user_id uuid NOT NULL,
  organization_id uuid NOT NULL,
  PRIMARY KEY (user_id, organization_id)
);
CREATE TABLE public.test_records (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL,
  body text NOT NULL
);

INSERT INTO public.test_memberships VALUES
  ('00000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001'),
  ('00000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000002');

INSERT INTO public.test_records VALUES
  ('a0000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', 'synthetic-alpha'),
  ('b0000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000002', 'synthetic-bravo');

ALTER TABLE public.test_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.test_records ENABLE ROW LEVEL SECURITY;

CREATE POLICY membership_self_read ON public.test_memberships
  FOR SELECT TO authenticated
  USING (user_id = auth.uid());

CREATE POLICY records_member_read ON public.test_records
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.test_memberships m
      WHERE m.user_id = auth.uid()
        AND m.organization_id = test_records.organization_id
    )
  );

CREATE POLICY records_member_update ON public.test_records
  FOR UPDATE TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.test_memberships m
      WHERE m.user_id = auth.uid()
        AND m.organization_id = test_records.organization_id
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.test_memberships m
      WHERE m.user_id = auth.uid()
        AND m.organization_id = test_records.organization_id
    )
  );

CREATE POLICY records_member_insert ON public.test_records
  FOR INSERT TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.test_memberships m
      WHERE m.user_id = auth.uid()
        AND m.organization_id = test_records.organization_id
    )
  );

CREATE POLICY records_member_delete ON public.test_records
  FOR DELETE TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.test_memberships m
      WHERE m.user_id = auth.uid()
        AND m.organization_id = test_records.organization_id
    )
  );

GRANT USAGE ON SCHEMA public, auth TO authenticated;
GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated;
GRANT SELECT ON public.test_memberships TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.test_records TO authenticated;

-- Authenticate synthetic user A, belonging only to organization A.
SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000001', false);

DO $$
DECLARE visible_count integer;
DECLARE visible_body text;
BEGIN
  SELECT count(*) INTO visible_count FROM public.test_records;
  IF visible_count <> 1 THEN
    RAISE EXCEPTION 'FAIL: tenant A expected 1 visible row, got %', visible_count;
  END IF;

  SELECT body INTO visible_body FROM public.test_records
  WHERE id = 'a0000000-0000-4000-8000-000000000001';
  IF visible_body <> 'synthetic-alpha' THEN
    RAISE EXCEPTION 'FAIL: tenant A cannot read its own fixture row';
  END IF;

  IF EXISTS (
    SELECT 1 FROM public.test_records
    WHERE id = 'b0000000-0000-4000-8000-000000000002'
  ) THEN
    RAISE EXCEPTION 'FAIL: tenant A can see tenant B record';
  END IF;

  UPDATE public.test_records SET body = 'tampered-by-alpha'
  WHERE id = 'b0000000-0000-4000-8000-000000000002';
  GET DIAGNOSTICS visible_count = ROW_COUNT;
  IF visible_count <> 0 THEN
    RAISE EXCEPTION 'FAIL: tenant A updated tenant B record';
  END IF;

  -- UPDATE USING alone is insufficient: WITH CHECK must block tenant reassignment.
  BEGIN
    UPDATE public.test_records
       SET organization_id = '20000000-0000-4000-8000-000000000002'
     WHERE id = 'a0000000-0000-4000-8000-000000000001';
    RAISE EXCEPTION 'FAIL: tenant A moved its own row into tenant B';
  EXCEPTION WHEN insufficient_privilege THEN
    NULL;
  END;

  INSERT INTO public.test_records(id, organization_id, body)
  VALUES (
    'c0000000-0000-4000-8000-000000000003',
    '10000000-0000-4000-8000-000000000001',
    'synthetic-alpha-insert'
  );

  BEGIN
    INSERT INTO public.test_records(id, organization_id, body)
    VALUES (
      'd0000000-0000-4000-8000-000000000004',
      '20000000-0000-4000-8000-000000000002',
      'forbidden-cross-tenant-insert'
    );
    RAISE EXCEPTION 'FAIL: tenant A inserted a tenant B row';
  EXCEPTION WHEN insufficient_privilege THEN
    NULL;
  END;

  DELETE FROM public.test_records
  WHERE id = 'b0000000-0000-4000-8000-000000000002';
  GET DIAGNOSTICS visible_count = ROW_COUNT;
  IF visible_count <> 0 THEN
    RAISE EXCEPTION 'FAIL: tenant A deleted tenant B record';
  END IF;

  DELETE FROM public.test_records
  WHERE id = 'c0000000-0000-4000-8000-000000000003';
  GET DIAGNOSTICS visible_count = ROW_COUNT;
  IF visible_count <> 1 THEN
    RAISE EXCEPTION 'FAIL: tenant A could not delete its own synthetic row';
  END IF;
END
$$;

RESET ROLE;

-- Authenticate synthetic user B, belonging only to organization B.
SET ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000002', false);
DO $$
DECLARE visible_count integer;
BEGIN
  SELECT count(*) INTO visible_count FROM public.test_records;
  IF visible_count <> 1 THEN
    RAISE EXCEPTION 'FAIL: tenant B expected 1 visible row, got %', visible_count;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.test_records
    WHERE id = 'b0000000-0000-4000-8000-000000000002'
      AND body = 'synthetic-bravo'
  ) THEN
    RAISE EXCEPTION 'FAIL: tenant B cannot read its own fixture row';
  END IF;
END
$$;
RESET ROLE;

-- Superuser assertion: cross-tenant update attempt made no change.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM public.test_records
    WHERE id = 'b0000000-0000-4000-8000-000000000002'
      AND body = 'tampered-by-alpha'
  ) THEN
    RAISE EXCEPTION 'FAIL: cross-tenant update changed tenant B data';
  END IF;
END
$$;

SELECT 'PASS: synthetic tenant SELECT/INSERT/UPDATE/DELETE isolation and UPDATE WITH CHECK' AS result;
