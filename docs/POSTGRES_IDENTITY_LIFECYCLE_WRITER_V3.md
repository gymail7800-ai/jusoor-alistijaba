# PostgreSQL Identity Lifecycle Writer — Jusoor V3

Status: development-only adapter, schema draft, and disposable PostgreSQL integration tests. No live Supabase changes.

## Implemented

- `PostgresIdentityLifecycleRepository` implements the lifecycle repository contract using parameterized DB-API statements.
- Membership and channel-binding state changes use `SELECT ... FOR UPDATE`, validate the expected current state, and update inside one transaction.
- Each mutation inserts its metadata-only audit event in the same transaction. An audit failure rolls back the state change.
- Channel actor references reach the repository only as a 64-character HMAC-SHA256 digest. Proof tokens and raw actor references are not adapter parameters.
- The audit table stores fixed action/reason codes, UUID references, a resource reference, and timestamps. It does not store message text, phone numbers, proof tokens, raw channel identifiers, or free-form reasons.
- The audit writer has SELECT/INSERT only; UPDATE and DELETE are not granted.
- The SQL draft defines a NOLOGIN, table-scoped `jusoor_identity_writer` role with BYPASSRLS because FORCE RLS is enabled on the private tables. This is still a privileged server-only role. Its credentials must never exist in a browser, bot, or AI-agent environment. Deployment must grant membership only to a dedicated trusted backend identity after a separate threat review.

## Verification

The GitHub Actions workflow provisions a disposable PostgreSQL 16 service, applies the SQL draft, checks RLS/grants, and runs the DB-API integration tests with synthetic identities. It does not connect to the existing Supabase project and uses no production beneficiary data.

## Important limits

- Organization and user references must be UUID strings matching the draft's `organizations.id` and `auth.users.id` assumptions.
- The adapter is not connected to an HTTP route, Supabase Auth, the live Supabase project, Telegram, LangBot, or CrewAI.
- The injected connection factory and database credentials are not configured here.
- The `BYPASSRLS` writer role is not a generic app role. It is table-scoped by grants, but still bypasses row policies on any table for which it separately receives privileges.
- No key-version column or HMAC key rotation/rebind workflow exists yet.
- Audit actor/target UUID references are pseudonymous identifiers, not anonymous data; access and retention still require governance.
- This is not production-ready and must not be used with real beneficiary records.

## Files

- `supabase/drafts/20261209_identity_store_schema.sql`
- `services/ai-engine/jusoor_ai_engine/postgres_identity_lifecycle_repository.py`
- `services/ai-engine/tests/integration/identity_store_postgres.sql`
- `services/ai-engine/tests/integration/test_postgres_identity_lifecycle.py`
- `.github/workflows/validate-identity-store-postgres.yml`
