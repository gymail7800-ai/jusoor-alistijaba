# Channel Binding Lifecycle API — Jusoor V3

## Status

An account-side channel-binding inventory and revocation slice has been added
to the development branch. The router is intentionally **unmounted**. It is
not a live API and does not connect to Supabase Auth, LangBot, or CrewAI.

## Endpoints

- `GET /internal/channel-bindings?organization_ref=<uuid>`
  - Requires a verified bearer token and exactly one active membership in the
    requested organization.
  - Ordinary members see only their own bindings.
  - A role with the `manage_members` capability sees the organization's
    bindings.
  - Response includes only binding reference, platform, bot reference, status,
    activation time, and whether the binding belongs to the caller.
  - Raw actor IDs, HMAC actor digests, and member subject IDs are never returned.

- `DELETE /internal/channel-bindings/{binding_ref}`
  - Requires a verified bearer token and a current active membership in the
    binding's organization.
  - A member may revoke their own binding. A `system_admin` may revoke another
    member's binding in that organization.
  - Writes a metadata-only `channel_binding_revoked` audit event in the same
    transaction as the binding state change.
  - Uses fixed reason codes: `user_request` or `administrative_cleanup`.

## Authorization and transaction boundary

The API checks the caller's active membership before reading or returning
binding inventory. The PostgreSQL lifecycle writer independently rechecks the
caller's active membership while locking both the binding and membership rows
inside the revocation transaction. It allows self-revocation or a
`system_admin` revocation only, and verifies that the audit event references
match the locked binding. A stale membership cannot revoke a link after being
suspended or revoked.

The inventory adapter uses the read-only identity connection and its SQL query
joins the caller's membership row, requiring it to remain active and granting
organization-wide visibility only when the current database role is
`system_admin`. The mutation adapter uses the dedicated identity writer role.
Both connection factories must be server-side and isolated; neither role may
be granted to browser, anon, authenticated, service-role, or agent code.

## Verification

- API tests cover owner-only visibility, admin visibility, inactive membership,
  own revocation, admin revocation, unauthorized cross-member revocation,
  repeated revocation, invalid bearer tokens, and response privacy.
- Repository tests cover parameterized inventory queries and mapping.
- Ephemeral PostgreSQL tests cover transactional self-revocation, suspended
  membership denial, and system-admin revocation with audit insertion.

## Remaining gates

- The API router remains unmounted pending a reviewed host application,
  real Supabase JWT verification, secret-manager-backed server adapters,
  rate limits, and deployment review.
- No session expiry/idle timeout store or session revocation service has been
  implemented yet. Binding activity and membership are rechecked by the
  existing identity resolver on each identity resolution, but there is not yet
  a durable channel-session model.
- No agent dispatch is connected. CrewAI must remain behind a separate
  authorization and human-approval boundary.
- HMAC key identifiers, rotation, and binding re-hash migration remain open.

## Non-actions

No live Supabase schema, Auth configuration, secrets, production data,
LangBot deployment, CrewAI runtime, production branch, merge, or deployment
was changed or accessed. All PostgreSQL integration tests use an ephemeral
synthetic database in CI.
