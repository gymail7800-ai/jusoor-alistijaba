# Read-only Supabase membership directory (development design)

**Status:** adapter and mocked DB-API tests added; SQL is a draft only. No database was contacted or changed.

## Lookup flow

1. `SupabaseJWTVerifier` verifies the asymmetric access token and extracts `sub`.
2. `ReadOnlyMembershipDirectory` validates that subject as a UUID.
3. In a transaction, it sets `request.jwt.claim.sub` locally, then executes a parameterized, read-only lookup.
4. The database's forced RLS policy uses `auth.uid()` to restrict the reader to that subject's own membership row.
5. Exactly one active membership is required. Zero, multiple, malformed, inactive, or database-error results deny access.
6. `resolve_principal` combines verified subject and trusted membership; request fields and JWT role/tenant metadata remain ignored.

## Required database contract

See [`sql/humanitarian/jusoor_memberships_draft.sql`](../../sql/humanitarian/jusoor_memberships_draft.sql).

The draft assumes a dedicated `jusoor_membership_reader` role that:
- is not table owner and has no `BYPASSRLS`;
- has SELECT only on `public.jusoor_memberships`;
- is not exposed to browsers or untrusted clients;
- runs only after the application verifies the Supabase JWT and sets transaction-local subject context.

**Important trust boundary:** the transaction-local `request.jwt.claim.sub` value is set by the trusted API process. A direct DB login can set that value too; therefore this RLS rule is defense against accidental unscoped queries, not protection against a compromised API or leaked DB credential. The DB login must remain server-side, and the API must derive the subject only from a cryptographically verified access token. The SQL draft now creates the non-login group role idempotently; a separate restricted login still must be provisioned out-of-band and granted membership in that group.

The v1 adapter deliberately supports one active tenant per user. Multiple active memberships are treated as ambiguous and denied; tenant switching needs a separate explicit, audited design.

## Not enabled

- SQL has **not** been applied.
- No database connection string, password, service-role key, or JWT secret has been added.
- No runtime database driver/connection factory has been configured.
- No FastAPI middleware, protected route, login/signup UI, or production authorization has been mounted.
- Existing demo and AI Engine feature gates remain unchanged.

Before enabling: confirm the exact development project and asymmetric signing mode, provision a restricted DB login out-of-band, apply reviewed SQL in a non-production environment, run live RLS/IDOR tests, then perform independent security review. Keep all humanitarian fixtures synthetic until the documented DPIA, safeguarding, partner-authority, and release gates are approved.
