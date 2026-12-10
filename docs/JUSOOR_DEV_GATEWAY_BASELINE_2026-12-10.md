# Jusoor V3 isolated gateway database baseline

Date: 2026-12-10
Target: Supabase project `jusoor-dev` only
Project ref: `mvwngbgdjwwhfobfiudl`
Development branch: `jusoor-v3-development`

## Applied migrations

- `20261210093012` — `jusoor_gateway_foundation`
- `20261210093053` — `narrow_identity_writer_privileges`

The first migration establishes the eight gateway tables, foreign keys, check constraints, indexes, RLS, and dedicated backend roles. The second migration narrows the identity writer to only the columns used by the lifecycle repository.

## Verified state

- Eight expected tables exist and are empty.
- RLS is enabled and forced on all eight tables.
- No table-level SELECT privilege is granted to `anon`, `authenticated`, or `service_role`.
- No RLS policies exist yet. This is intentionally fail-closed; application access is not enabled.
- Six backend roles are NOLOGIN and BYPASSRLS. They are not granted to any non-`postgres` role.
- Identity writer can transition membership/binding lifecycle status but cannot change membership roles, organization IDs, actor hashes, or mutate/delete audit records.
- Supabase security and performance issue checks returned no warning-or-higher issues at the time of verification.
- Generated TypeScript database types are stored in `supabase/database.types.ts`.

## Validation artifacts

- `supabase/tests/gateway_foundation_migration.sql` — disposable PostgreSQL fixture for migration, RLS, and least-privilege assertions.
- `services/ai-engine/tests/integration/test_gateway_foundation_adapters.py` — adapter integration against the tracked migration and dedicated database roles, using synthetic identities only.
- `.github/workflows/validate-gateway-foundation-migration.yml` — CI workflow for migration, grants, and adapter integration.

Verified GitHub Actions run `48516620010` completed successfully. The migration/grant fixture passed and the adapter integration suite reported **3 passed**. It exercised identity writer/reader, approval service, execution authorizer, execution worker, and status reader roles; atomic approval consumption/outbox enqueue; safe repeated enqueue; requester-scoped status; and identity/audit transaction rollback.

The isolated V3 preview safety and browser workflow also passed after fixing the validator's missing `validPreviewGps` helper in its synthetic state test (run `48516735404`). This is a preview validation result, not production certification.

The migrations remain applied only to `jusoor-dev`; the adapter integration tests ran against an ephemeral PostgreSQL 16 CI database and did not create records in the Supabase development project.

## Explicit non-actions

- No changes to the original `jusoor` project.
- No production database changes.
- No Auth users, organizations, memberships, or beneficiary records created.
- No secrets, keys, or provider credentials read or copied.
- No client-facing RLS policies or browser grants added.
- No application runtime or production deployment activated.

## Remaining blockers before runtime integration

1. Provision a dedicated server login and grant only the required NOLOGIN backend roles after credential storage and rotation are designed. Do not use `service_role` for these adapters.
2. Add authorization-aware server endpoints; keep direct browser access disabled.
3. Implement and test tenant-specific policies only for data that is intentionally exposed to authenticated clients.
4. Configure the HMAC approval digest key and external provider idempotency adapter only after explicit secret/credential setup approval.
5. Keep all runtime routes unmounted until end-to-end security tests pass.
6. Run the complete end-to-end security suite after the server login and runtime adapters exist; current tests do not prove a real network-authenticated service path or provider idempotency.
