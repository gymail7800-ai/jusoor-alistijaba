-- DEV-ONLY hardening follow-up: remove public schema from the SECURITY DEFINER search_path.
alter function public.submit_jusoor_dev_registration_atomic(
  text, text, text, integer, integer, text, text, text, text, text, integer,
  integer, integer, integer, text, text, text, boolean
) set search_path = pg_catalog, jusoor_registration_contract_test;
