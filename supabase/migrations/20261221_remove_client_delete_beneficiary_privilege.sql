-- Browser-facing roles have no legitimate delete workflow for beneficiary
-- records. Keep administrative/service-role maintenance separate.
REVOKE DELETE
ON TABLE public.beneficiaries, public.beneficiary_pii
FROM anon, authenticated;
