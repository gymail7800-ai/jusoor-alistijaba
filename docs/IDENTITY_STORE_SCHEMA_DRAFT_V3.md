# Identity Store & Channel Binding Schema Draft — Jusoor V3

**Status:** Review-only SQL draft; not applied, not a migration, not production-ready.  
**Branch:** `jusoor-v3-development`

## Purpose

Define persistent data contracts for the identity resolver without connecting to the current Supabase project. The Python resolver already consumes repository Protocols; this stage specifies a possible isolated-test backing schema.

## Proposed tables

### `organization_memberships`

- One row per organization/user pair.
- References `auth.users(id)` and `organizations(id)`.
- Role constrained to the human V3 roles; `ai_agent` is deliberately not a human membership.
- Membership states: invited, active, suspended, revoked.
- Activation requires an approving user and timestamp.
- Unique organization/user pair prevents ambiguous duplicate membership rows.

### `channel_bindings`

- Binds platform + bot/account reference + HMAC-SHA256 actor digest to one organization membership.
- Stores no raw Telegram/platform actor ID.
- Unique platform/bot/actor digest prevents one external identity being bound twice.
- Activation/revocation is explicit and attributed.
- Composite foreign key ensures the binding belongs to an existing membership.

## Access model

- RLS enabled and forced on both tables.
- No browser grants for `PUBLIC`, `anon`, or `authenticated`.
- The draft grants the Supabase `service_role` table operations only as a provisional server-adapter path. This role bypasses RLS and is highly privileged; it must never reach a browser, channel adapter, or AI agent. A dedicated restricted database role/function is preferable where the deployment supports it.
- No permissive browser policies are defined.

## Files

- `supabase/drafts/20261209_identity_store_schema.sql`: proposed schema only.
- `supabase/drafts/verify_identity_store_schema.sql`: post-apply catalog checks only.

## Preconditions and unresolved design decisions

1. Confirm the isolated target has `public.organizations(id uuid)` and Supabase `auth.users(id)`.
2. Decide whether memberships are single-role per organization or require an explicit many-to-many role model. Current unique pair means one role per organization/user.
3. Implement trusted invitation and approval flows, channel proof-of-control, revocation, HMAC key rotation, and metadata-only audit.
4. Implement a server-only repository adapter with narrow database privileges and no client-supplied organization/role/subject claims.
5. Test RLS and grants using synthetic users for anon, authenticated, and server identities.
6. Review backup/restore, migration rollback, uniqueness conflicts, deletion/retention, and operational key rotation.

## Explicit non-actions

No SQL was executed. No Supabase branch/project/schema/table/policy/grant/function/secret was changed. No user or beneficiary records were read. No production connection or deployment was made. This draft is not placed under `supabase/migrations/` and must not be applied to the current project.
