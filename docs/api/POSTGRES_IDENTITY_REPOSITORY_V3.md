# PostgreSQL Identity Repository Adapter — V3

Status: development-only read adapter; not connected to any live Supabase project.

## Added implementation

`services/ai-engine/jusoor_ai_engine/postgres_identity_repository.py` implements the existing `MembershipRepository` and `ChannelBindingRepository` protocols with parameterized, read-only PostgreSQL queries.

- Membership lookup returns all organization memberships so the resolver can reject ambiguous organizations and inactive memberships.
- Channel lookup matches the exact platform, server-managed bot reference, and HMAC actor digest.
- The adapter has no create/update/delete methods.
- Database errors are allowed to propagate to the identity resolver, which converts them to fail-closed outcomes without exposing backend details.
- Connection creation is injected. Production credentials and the service-role connection must remain server-only and must never be accepted from client/channel payloads.

## Tests and limits

Unit tests use a fake DB-API connection to verify row mapping, inactive states, parameterized SQL, and failure behavior. They do not prove PostgreSQL connectivity or Supabase Auth integration. The separate ephemeral PostgreSQL workflow validates the draft schema and constraints, not this Python adapter against a live Supabase instance.

## Not implemented

No membership invitation/approval/revocation workflow, channel ownership proof, HMAC key management, database write adapter, HTTP route, live connection pool, Supabase credentials, or production integration is included. The schema remains in `supabase/drafts/` and has not been applied to any project.
