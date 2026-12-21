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

## Test performed

A transaction inserted a synthetic beneficiary with a linked synthetic PII row using the production-shaped columns and explicit `pending` status, then rolled back.

Verification after rollback returned zero rows for the synthetic reference. No test data persisted.

Security metadata verified:
- RLS enabled on both tables.
- anon schema usage = false.
- anon SELECT = false.
- authenticated SELECT = false.
- service_role INSERT = true.

## Remaining test work

This is schema parity and a rollback smoke test only. It does not yet prove:
- Edge Function HTTP behavior.
- CAPTCHA verification.
- Durable rate limiting and concurrent idempotency.
- Staff membership authorization.
- Production lifecycle transitions.
- Public registration frontend migration.

Do not deploy or expose the schema. Do not apply the migration to production.
