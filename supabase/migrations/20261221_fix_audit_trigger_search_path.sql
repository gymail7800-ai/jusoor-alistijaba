-- Restrict name resolution for the append-only audit trigger function.
-- Applied and verified in the production Supabase project on 2026-12-21.
ALTER FUNCTION public.prevent_audit_events_mutation()
  SET search_path = pg_catalog;
