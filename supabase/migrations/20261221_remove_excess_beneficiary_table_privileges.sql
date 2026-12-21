-- Remove table-level capabilities that browser clients do not need.
-- This intentionally preserves current SELECT/INSERT/UPDATE/DELETE behavior
-- until frontend data paths are migrated and tested separately.
REVOKE TRUNCATE, REFERENCES, TRIGGER
ON TABLE public.beneficiaries, public.beneficiary_pii
FROM anon, authenticated;
