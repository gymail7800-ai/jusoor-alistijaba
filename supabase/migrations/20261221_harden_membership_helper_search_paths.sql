-- Both SECURITY DEFINER membership helpers use schema-qualified application
-- objects and auth.uid(); pin name resolution to pg_catalog.
ALTER FUNCTION public.is_app_admin()
  SET search_path = pg_catalog;

ALTER FUNCTION public.is_verified_portal_staff()
  SET search_path = pg_catalog;
