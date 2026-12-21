# Dev public-registration atomic persistence harness

**Scope:** synthetic development-only persistence harness in Supabase project `jusoor-dev` (`mvwngbgdjwwhfobfiudl`). These migrations must never be applied to production.

## What was added

- Private-schema idempotency table storing a request key, SHA-256 payload fingerprint, and beneficiary UUID.
- Private-schema durable rate-limit bucket table.
- A narrowly granted `public.submit_jusoor_dev_registration_atomic` RPC, callable by `service_role` only. It writes to the production-shaped synthetic tables in `jusoor_registration_contract_test`.
- Advisory transaction locks serialize concurrent retries for the same idempotency key and requests sharing a rate bucket.
- Reusing a key with the same payload returns the original tracking reference; reusing it with a different payload is rejected.
- Beneficiary, linked PII, and idempotency rows are inserted within one database transaction. An error rolls back the complete function call.
- Rate policy values are passed by the trusted server caller and bounded by the RPC. The test uses 2 requests per 600 seconds only as a fixture value; this is not a production policy decision.
- The SECURITY DEFINER RPC has a fixed search path containing only `pg_catalog` and the private fixture schema.

## Verification performed in jusoor-dev

A transaction-only SQL test ran as `service_role` and ended with `ROLLBACK`. It verified:

1. First submission creates one beneficiary/PII pair and reports `replayed=false`.
2. Same idempotency key and same payload returns the same reference and `replayed=true`.
3. Same idempotency key with a different payload fingerprint is rejected.
4. Two requests in a test bucket are accepted and the third is rejected under the test-only 2/600 policy.
5. The linked beneficiary/PII pair exists inside the test transaction.

A separate privilege/RLS query verified:

- `anon` cannot execute the RPC.
- `authenticated` cannot execute the RPC.
- `service_role` can execute the RPC.
- RLS is enabled on both new private-schema tables.

A post-test count query confirmed zero rows remain in the synthetic beneficiaries, PII, idempotency, and rate-limit tables after rollback.

The Supabase security advisor reports `rls_enabled_no_policy` for the new private tables (and other pre-existing tables). This is intentional deny-by-default for the private fixture: public client roles have no schema/table access, while the trusted service role has the required access. No broad RLS policies were added. Other pre-existing advisor findings are outside this change and need separate review.

All synthetic test writes were rolled back. No production project, real beneficiary rows, or real personal data were used.

## Explicitly not completed

- No public HTTP Edge Function or browser integration has been added.
- No CAPTCHA provider or secret has been selected/configured.
- No production rate-limit threshold or window has been selected.
- No family-size calculation rule has been selected; `family_size` is an explicit input to this test RPC.
- The function omits `status`, so the synthetic table's existing default remains in force. No lifecycle policy or status transition is introduced.
- No production migration, function deployment, PR merge, or live registration was performed.
- Rate-bucket expiry/cleanup and operational monitoring need a production design before release.

## Test command

Run `supabase/tests/dev_public_registration_atomic_persistence.sql` only against `jusoor-dev` after applying the matching dev-only migrations.
