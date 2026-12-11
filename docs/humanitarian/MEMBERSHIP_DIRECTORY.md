# Read-only Supabase membership directory (development design)

**Status:** adapter now targets the existing `public.organization_memberships` table. Mocked unit tests cover the schema contract and explicit role mapping. No Supabase project or database was contacted or changed by this adapter update.

## Authoritative membership source

The v1 membership source is the existing `public.organization_memberships` table:

- `organization_id` is the tenant identifier.
- `user_id` is the Supabase Auth subject.
- `role` is the stored database role.
- `status = 'active'` is required for access.

Do not create or use a parallel `jusoor_memberships` table. The former draft at `sql/humanitarian/jusoor_memberships_draft.sql` is superseded and intentionally retained as a non-executable notice only.

## Explicit role mapping

The adapter maps only these database roles:

| Database role | Humanitarian API role |
|---|---|
| `field_agent` | `case_worker` |
| `reviewer` | `reviewer` |
| `independent_auditor` | `auditor` |

All other database roles are denied by default. In particular, `system_admin` is not silently mapped to `supervisor` or any other role. Donor, procurement, and delivery roles are outside this humanitarian API policy until separately designed and reviewed.

## Lookup flow

1. `SupabaseJWTVerifier` verifies the asymmetric access token and extracts `sub`.
2. `ReadOnlyMembershipDirectory` validates that subject as a UUID.
3. In a transaction, it sets `request.jwt.claim.sub` locally, then performs a parameterized read-only lookup against `public.organization_memberships`.
4. The database RLS policy must restrict the reader connection to that subject's own membership row.
5. Exactly one active organization membership is required. Zero, multiple, malformed, unsupported-role, inactive, or database-error results deny access.
6. `resolve_principal` combines verified subject and trusted membership; request fields and JWT role/tenant metadata remain ignored.

The v1 Principal contract supports one active organization per user. Multiple active memberships are treated as ambiguous and denied; tenant switching requires a separate explicit, audited design.

## Database connection and RLS activation gates

The adapter is not yet configured with a live connection factory. The current development project must be reviewed to determine the exact database login/role and grants needed for a server-side, non-BYPASSRLS reader. The existing RLS policy for authenticated users must not be assumed to authorize a separate reader role.

Before enabling the adapter, independently review and test:
- a dedicated server-only login with SELECT limited to `organization_memberships`;
- a narrowly scoped RLS policy for that role using `auth.uid()`, if the chosen connection role requires one;
- transaction-local subject handling and rollback/reset behavior;
- zero-row, multiple-row, cross-organization, suspended-membership, and unsupported-role cases;
- live RLS/IDOR tests using synthetic identities only.

No broad policy, service-role credential, or browser access should be introduced to make the adapter work.

## Not enabled

- No new membership table has been created and no SQL draft has been applied.
- No database grants or RLS policies have been changed.
- No database connection string, password, service-role key, or JWT secret has been added.
- No runtime database connection factory has been configured.
- No FastAPI middleware, protected route, login/signup UI, or production authorization has been mounted.
- Existing demo and AI Engine feature gates remain unchanged.

Keep all humanitarian fixtures synthetic until the documented DPIA, safeguarding, partner-authority, and release gates are approved.
