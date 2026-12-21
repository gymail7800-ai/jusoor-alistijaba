# Production-Shaped Synthetic Registration Fixture — 2026-12-21

## Scope

A private-schema fixture was created in the Supabase development project to mirror the verified production columns, defaults, and table constraints for `public.beneficiaries` and `public.beneficiary_pii`.

Schema: `jusoor_registration_contract_test`

This is a test-only schema, not exposed through the Data API. It is not a production migration.

## Verified parity

The fixture reproduces all inspected production columns, data types, nullability, and defaults for both tables, including:
- UUID primary keys and generated IDs.
- Required unique `ref_code`.
- Required `gov` and `district`.
- Family counts, housing, priority, vulnerability, status and duplicate metadata.
- PII name/contact/consent fields.
- Unique PII `beneficiary_id`.
- PII foreign key to beneficiary with `ON DELETE CASCADE`.
- Self-reference `duplicate_of` with `ON DELETE SET NULL`.
- Production's `status` default of `active`.

No invented `review_status` column or pending default was added. This deliberately preserves the production lifecycle mismatch rather than masking it.

## Security boundary

- RLS is enabled on both tables.
- `anon` and `authenticated` have no schema usage or table SELECT/INSERT grants.
- `service_role` has schema usage and table privileges for controlled test operations.
- No policies are defined for public or authenticated access.
- The schema is private and separate from the existing `jusoor_security_test` fixture.

The Supabase security advisor reports `rls_enabled_no_policy` for these two fixture tables. This is expected for the current private, deny-by-default test schema: no public or authenticated policies are intended. The advisor also reports the same informational condition on several existing public tables; those are outside this fixture change and were not modified.

## Tests performed

1. A transaction inserted a synthetic beneficiary and linked synthetic PII row using the production-shaped columns, then rolled back.
2. A second rollback-only transaction verified:
   - `status` defaults to `active`.
   - A null required `gov` value is rejected.
   - Duplicate `ref_code` is rejected.
   - A second PII row for the same `beneficiary_id` is rejected.
   - Deleting a beneficiary cascades to its PII row.
   - Deleting a referenced beneficiary sets another row's `duplicate_of` to null.
3. A post-test count confirmed zero remaining synthetic beneficiary and PII rows.

All assertions completed without a database error. No test data persisted.

## Remaining test work

This is schema parity and database-constraint verification only. It does not yet prove:
- Edge Function HTTP behavior.
- CAPTCHA verification.
- Durable rate limiting and concurrent idempotency.
- Staff membership authorization.
- Production lifecycle transitions.
- Public registration frontend migration.

Do not deploy or expose the schema. Do not apply the migration to production.
