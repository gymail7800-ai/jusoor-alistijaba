# Jusoor development runtime wiring — phase gate

Base: `main` at `5f4d0547950aa921a6b51bb4a662fcce08f42ad5`.
Target database: `jusoor-dev` only (`mvwngbgdjwwhfobfiudl`).
Production project `jusoor`, Render services, public website and external integrations are out of scope.

## Delivered in this phase
- Dedicated feature branch for runtime wiring and reviewable migration hardening.
- Internal AI queue tables and append-only event log exist in the dev database.
- RLS is enabled and forced. Anonymous, authenticated, and generic service_role table access is revoked.
- Queue producer/worker roles are NOLOGIN and NOBYPASSRLS with explicit scoped policies. They are intentionally not yet granted to any login role.
- Existing approval-gated execution outbox remains separate from internal AI work.

## Not activated
No login credentials or membership grants have been created for the queue roles. No worker process is deployed or running. No Supabase service key is stored in GitHub. No registration router or appeal router is mounted. The old browser interface still contains direct database reads/writes and must not be connected to sensitive beneficiary tables until replaced with a server-side API. No CrewAI provider, paid model, Telegram, donor messaging, or external side effect is enabled.

## Next implementation gates
1. Build a server-only queue adapter using a dedicated least-privilege login/connection role and test atomic claims, lease expiry, stale-token fencing, retry/dead-letter, and idempotency.
2. Build and test a server-side registration/appeal gateway; reconcile the existing HTML field names with the actual schema and eliminate direct PII table access from the browser.
3. Add synthetic end-to-end tests for anonymous, authenticated, staff, reviewer, and admin access.
4. Review deployment topology and secret injection for the dev service before enabling any worker.
5. Obtain separate approval before enabling live AI provider calls, external messages, production changes, or deployment.

## Rollback
The new role-policy hardening migration can be rolled forward only by a separately reviewed migration. Do not drop the queue tables: they are currently empty and no application runtime uses them. If the dev queue must be disabled, revoke role-specific grants and policies first; retain schema and audit rows for inspection.
