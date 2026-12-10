-- Synthetic fixture for the read-only launch preflight CI test.
-- This file is ONLY for a disposable PostgreSQL service in GitHub Actions.
-- Never run this fixture against any Supabase project or production database.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN;
  END IF;
END
$$;

CREATE SCHEMA storage;
CREATE TABLE storage.buckets (
  id text PRIMARY KEY,
  name text NOT NULL,
  public boolean NOT NULL DEFAULT false,
  file_size_limit bigint,
  allowed_mime_types text[]
);
INSERT INTO storage.buckets (id, name, public)
VALUES ('synthetic-fixture', 'synthetic-fixture', false);

CREATE TABLE public.launch_fixture (
  id integer PRIMARY KEY,
  note text NOT NULL
);
ALTER TABLE public.launch_fixture ENABLE ROW LEVEL SECURITY;
CREATE POLICY launch_fixture_anon_read
  ON public.launch_fixture
  FOR SELECT TO anon
  USING (true);
GRANT SELECT ON public.launch_fixture TO anon;

CREATE FUNCTION public.launch_fixture_definer()
RETURNS integer
LANGUAGE sql
SECURITY DEFINER
AS $function$
  SELECT 1;
$function$;

CREATE FUNCTION public.launch_fixture_trigger_fn()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
  RETURN NEW;
END;
$function$;

CREATE TRIGGER launch_fixture_trigger
BEFORE INSERT ON public.launch_fixture
FOR EACH ROW EXECUTE FUNCTION public.launch_fixture_trigger_fn();
