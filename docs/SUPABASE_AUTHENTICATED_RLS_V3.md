# Authenticated identity RLS — Jusoor V3

**Status:** Applied to the isolated Supabase Free development project `jusoor-dev` only.  
**Migration:** `20261210000300_authenticated_identity_read_policies.sql`  
**Git branch:** `jusoor-v3-development`

## Effective browser permissions

- `authenticated` can SELECT only its own rows in `organization_memberships`, based on the verified `auth.uid()` claim.
- `authenticated` can SELECT an organization only when it has an `active` membership in that organization.
- `anon` has no SELECT access to either identity table.
- `authenticated` has no INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, or TRIGGER privileges on these tables.
- Browser roles have no access to `channel_bindings`, `identity_lifecycle_audit`, approval requests/events, execution outbox, or execution events. These tables retain forced RLS and no browser policies.
- Existing backend roles remain NOLOGIN/BYPASSRLS and are not granted to browser roles. Their table/column grants remain separately scoped.

## Verification performed

1. Ephemeral PostgreSQL CI applies all three migrations and checks RLS, FORCE RLS, grants, and absence of browser access to backend-only tables.
2. Synthetic authenticated-user checks prove that a user sees their own memberships, sees only organizations where their membership is active, and cannot see another user's organization.
3. Synthetic anonymous checks prove no identity-table SELECT privilege.
4. Existing gateway adapter integration tests pass under dedicated NOLOGIN roles.
5. Supabase development project migration history records `authenticated_identity_read_policies`.
6. Live privilege inspection confirmed: anon organization read = false; authenticated organization read = true; authenticated update = false; authenticated channel-binding/gateway read = false; service_role organization read = false.
7. Supabase security checks still report six `RLS Enabled No Policy` informational findings on backend-only tables. These are intentional fail-closed tables, not public access grants.

## Important boundaries still outstanding

- This migration does not connect the browser preview to Supabase Auth.
- The demo's localStorage login remains untrusted and must never authorize real actions.
- No live Auth users or organization memberships were created.
- No public write policies, RPCs, or Edge Functions were enabled.
- Funding, supplier offers, delivery confirmation, and state transitions are not yet wired through a deployed authenticated server API.
- The Python JWT/JWKS and identity runtime remain server-side building blocks; deployment still needs a dedicated secret-backed database connection, an authenticated API boundary, and a reviewed integration test with synthetic Auth users.
- No production project, production branch, Render service, secrets, or real beneficiary data were changed.

## Server execution API boundary added (not mounted)

- Added `gateway_execution_api.py`, an unmounted FastAPI router that accepts only an execution intent and message text.
- It requires `request.state.authorized_channel_session` to be set by trusted server middleware; the browser cannot submit that object, role, subject, membership flag, record-access proof, or human-approval flag.
- It rejects expired sessions, delegates authorization/record-scope/approval checks to `GatewayExecutionService`, and returns a minimal response without exposing dispatcher output or internal exceptions.
- Added API tests for missing trusted session, spoofed identity/approval fields, session expiry, minimal response, and hidden internal errors.
- The router is deliberately not included in any running app and has no live dispatcher, database connection, or secret injection.

## Next integration gate

Build and test the trusted ASGI middleware that validates the Supabase JWT, resolves the active membership and channel binding, creates/touches a durable channel session, and places that verified session in request state. Then connect reviewed record-access and human-approval repositories to the execution service. Keep all routers unmounted until synthetic Supabase Auth users and full positive/negative API tests pass.
