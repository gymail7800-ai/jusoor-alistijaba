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
- `.github/workflows/validate-gateway-foundation-migration.yml` — CI workflow for that fixture.

The migration was applied successfully to `jusoor-dev` and recorded in its migration ledger. The new GitHub Actions workflow has not yet produced a verified run, so its CI result is pending.

## Explicit non-actions

- No changes to the original `jusoor` project.
- No production database changes.
- No Auth users, organizations, memberships, or beneficiary records created.
- No secrets, keys, or provider credentials read or copied.
- No client-facing RLS policies or browser grants added.
- No application runtime or production deployment activated.

## Remaining blockers before runtime integration

1. Run the new PostgreSQL CI fixture and fix any failures.
2. Reconcile the Python adapter SQL with the actual least-privilege grants using disposable PostgreSQL integration tests.
3. Provision a dedicated server login and grant only the required NOLOGIN backend roles after credential storage and rotation are designed. Do not use `service_role` for these adapters.
4. Add authorization-aware server endpoints; keep direct browser access disabled.
5. Implement and test tenant-specific policies only for data that is intentionally exposed to authenticated clients.
6. Configure HMAC approval digest key and external provider idempotency adapter only after explicit secret/credential setup approval.
7. Keep all runtime routes unmounted until end-to-end security tests pass.
