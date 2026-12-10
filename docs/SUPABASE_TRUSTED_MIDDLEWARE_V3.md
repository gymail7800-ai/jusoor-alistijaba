# Jusoor V3 — Trusted Supabase Identity Middleware

## Implemented on the development branch

- Verifies Supabase user access tokens using the project's asymmetric JWKS.
- Pins accepted algorithms to ES256 and RS256; legacy HS256 is denied pending a separately reviewed server-side design.
- Validates signature, issuer, audience, expiry, issued-at time, subject UUID, and authenticated role.
- Rejects anonymous Supabase sessions.
- Does not use user-editable user_metadata for authorization.
- Requires a trusted channel adapter to set a typed verified_channel_context.
- Requires an injected resolver to re-check active membership and channel binding and return a durable AuthorizedChannelSession.
- Verifies that the resolved session subject, organization, platform, and bot match the verified request context.
- Attaches the session to request.state.authorized_channel_session, the only identity source accepted by the internal gateway API.

## Not yet implemented / activation blockers

1. A production TrustedIdentityResolver backed by least-privilege identity/session repositories.
2. A production channel adapter that validates Telegram/webhook signatures before setting verified_channel_context.
3. An explicit expected-subject check inside the durable channel-session repository before it creates or touches a session.
4. Synthetic end-to-end tests against a disposable PostgreSQL instance, including active/inactive membership, wrong organization, revoked binding, expiry, and cross-user binding attempts.
5. A deployment-specific configuration review for the Supabase issuer and JWKS URL.

The middleware is a tested security-boundary component, not a complete production identity integration. The internal gateway router remains unmounted. Do not add live credentials, mount the router, dispatch CrewAI jobs, or enable real execution until every blocker is closed and separately reviewed.

## Configuration

Construct SupabaseJwtVerifier with the Supabase project Auth issuer and its public JWKS discovery URL. These are public verification endpoints, not secrets. Do not place a service-role key or JWT signing secret in this component.

## Verification

The unit tests use synthetic claims and synthetic channel/session data. They do not contact Supabase, create users, access real beneficiary data, or alter any database.
