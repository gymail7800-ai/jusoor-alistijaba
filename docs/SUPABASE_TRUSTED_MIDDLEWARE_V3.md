# Jusoor V3 — Trusted Supabase Identity Middleware

## Implemented on the development branch

- Verifies Supabase user access tokens using the project's asymmetric JWKS.
- Pins accepted algorithms to ES256 and RS256; legacy HS256 is denied pending a separately reviewed server-side design.
- Validates signature, issuer, audience, expiry, issued-at time, subject UUID, and authenticated role.
- Rejects anonymous Supabase sessions.
- Does not use user-editable user_metadata for authorization.
- Includes a Supabase web-channel adapter that verifies the JWT before HMAC-pseudonymizing the subject/session into a typed verified_channel_context. It must wrap the identity middleware.
- Includes a PostgreSQL resolver that checks the JWT subject against the active membership and active channel binding, then invokes the durable session guard.
- Verifies that the resolved session subject, organization, platform, and bot match the verified request context.
- Attaches the session to request.state.authorized_channel_session, the only identity source accepted by the internal gateway API.

## Not yet implemented / activation blockers

1. Wire the resolver, JWT verifier, trusted web-channel adapter, and separate restricted database connection factories into the server bootstrap. The resolver component exists but is not installed in a running app.
2. Wire the web adapter into the server bootstrap with injected HMAC keys; Telegram/HTTP-bot adapters still require their own upstream signature verification.
3. An explicit expected-subject check inside the durable channel-session repository before it creates or touches a session.
4. Run and extend synthetic end-to-end tests against disposable PostgreSQL for the new tracked channel-session migration, including active/inactive membership, wrong organization, revoked binding, expiry, and cross-user binding attempts.
5. A deployment-specific configuration review for the Supabase issuer and JWKS URL.

The middleware is a tested security-boundary component, not a complete production identity integration. The internal gateway router remains unmounted. Do not add live credentials, mount the router, dispatch CrewAI jobs, or enable real execution until every blocker is closed and separately reviewed.

## Configuration

Construct SupabaseJwtVerifier with the Supabase project Auth issuer and its public JWKS discovery URL. These are public verification endpoints, not secrets. Do not place a service-role key or JWT signing secret in this component.

## Verification

The unit tests use synthetic claims and synthetic channel/session data. They do not contact Supabase, create users, access real beneficiary data, or alter any database.


## New development-branch work

- Added `PostgresTrustedIdentityResolver` to query the binding and membership
  together under the dedicated NOLOGIN role, verify the JWT subject owns that
  binding, reject unknown roles/inactive rows, and call
  `PostgresChannelSessionRepository.authorize_and_touch`.
- Added tracked migration
  `supabase/migrations/20261210000400_channel_sessions.sql`; it creates the
  durable session table and grants only the session role the narrowly required
  lookup/lock/session/audit privileges.
- Updated the identity-store PostgreSQL CI workflow to apply the tracked
  migration in its disposable PostgreSQL service and run the session tests.
- Migration `20261210000400_channel_sessions` is applied to the isolated `jusoor-dev` Free project only. It has not been applied to production.
- The middleware, resolver, and gateway router remain unmounted; no runtime
  integration or live channel execution has been enabled.


## Development database verification

The migration was applied to the isolated `jusoor-dev` project after its
ephemeral PostgreSQL CI run passed. Verification confirmed:

- `public.channel_sessions` exists with RLS enabled and forced.
- The table currently contains zero rows.
- `jusoor_channel_session` is NOLOGIN and BYPASSRLS, with SELECT/INSERT/UPDATE
  on sessions, SELECT on membership/binding tables, and only column-level
  `UPDATE(id)` on the two identity tables for row locks.
- `anon`, `authenticated`, and `service_role` have no channel-session table
  privileges. `authenticated` retains only its previously approved own-
  membership/active-organization read policy.
- Supabase security/performance/health checks completed with no warning-or-
  higher findings in this check.

This confirms schema and grants only. It does not prove live app wiring or
production readiness.


The web adapter is a reusable boundary component only. It does not read secrets,
open database connections, or mount the gateway. Its HMAC keys and the
PostgreSQL connection factories must be injected by a separately reviewed
server bootstrap.
