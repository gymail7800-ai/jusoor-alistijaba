# Supabase membership reader security plan

**Status: design only — not a migration and not applied to any Supabase project.**

Target project for a future, separately approved integration: `jusoor-dev` only.
Authoritative source: `public.organization_memberships`. Do not create a parallel membership table.

## Objective

Allow the trusted AI Engine to resolve the authenticated user's one active organization membership using a dedicated, read-only database identity. Keep browser roles and the Supabase production project outside this path.

## Required database boundary

A future reviewed migration may:

1. Create a dedicated `NOLOGIN`, `NOBYPASSRLS` reader role.
2. Grant that role `USAGE` on schema `public` and `SELECT` only on `public.organization_memberships`.
3. Add a narrowly scoped SELECT RLS policy for that role whose predicate is `user_id = auth.uid()`.
4. Keep RLS enabled and forced on the membership table.
5. Grant the reader role only to a dedicated server-side login, or connect directly through an equivalent tightly scoped identity. Never grant it to `anon`, `authenticated`, browser clients, or a general-purpose service role.
6. Verify that the login has no inherited write privileges, no `BYPASSRLS`, no table ownership, and no unrelated role memberships.

Do not copy/paste or apply this plan as SQL. Before writing a migration, inspect the actual `jusoor-dev` table owner, grants, RLS state, existing policies, role memberships, and the installed `auth.uid()` behavior. Stop if any assumption differs.

## Runtime transaction contract

The current adapter sets `request.jwt.claim.sub` transaction-locally and performs a parameterized SELECT. The connection factory is not implemented.

Before connecting it, the factory must guarantee all of the following:

- It uses only the dedicated reader identity described above.
- The database transaction is active before the local subject is set.
- The subject comes exclusively from the `sub` claim returned by the cryptographically verified Supabase JWT verifier.
- The query and subject setting execute in the same transaction.
- The transaction is committed or rolled back before the connection returns to a pool; no subject context may leak to another request.
- The adapter never accepts organization, role, or user identifiers from request bodies, query parameters, or unverified token metadata.
- A connection error, RLS denial, malformed row, zero memberships, multiple active memberships, inactive status, or unsupported role denies access.

If the login is granted membership in a NOLOGIN reader role, the factory must explicitly enter that role within the transaction (for example with a transaction-local role switch) or connect as a login whose effective privileges are already exactly the reader role. The current adapter does not issue a role switch; do not assume it is already configured.

## Important trust limitation

`auth.uid()` reads the request subject from PostgreSQL request context. A holder of a direct database credential may be able to set that context themselves. Therefore the RLS predicate is a row-scope guard against accidental or unscoped queries; it is not a substitute for JWT verification and does not protect against compromise of the trusted API process or its reader credential.

The reader credential must remain server-side, secret-managed, narrowly scoped, rotated under an approved process, and absent from browser code, logs, repository files, and client bundles. Never use `service_role` or a `BYPASSRLS` identity as a shortcut.

## Required verification before activation

Use synthetic users and organizations only. On the isolated development project, test:

| Test | Expected result |
|---|---|
| Reader role selects its own active membership | One row |
| Reader role selects another user's membership | Zero rows |
| Reader role attempts INSERT, UPDATE, or DELETE | Permission denied |
| `anon` and `authenticated` attempt membership reads | No new access |
| Reader role attempts to read unrelated tables | Permission denied |
| No active membership | Access denied by application |
| More than one active organization | Access denied as ambiguous |
| Suspended/revoked membership | Access denied |
| Unknown role, including `system_admin` | Access denied |
| Invalid JWT / invalid subject | Rejected before directory lookup |
| Database outage or RLS misconfiguration | Fail closed |
| Pooled connection reused by another subject | No previous subject context |
| Cross-tenant object access | Denied by server authorization |

Also inspect effective privileges and role membership from PostgreSQL catalogs after any approved migration. Run negative tests using the actual reader login, not only a superuser or SQL editor session.

## Activation gates

- [ ] Confirm the exact schema and current grants on `jusoor-dev`.
- [ ] Review and approve the reader role, policy, and migration separately.
- [ ] Implement and test the connection factory and transaction cleanup.
- [ ] Run integration tests with synthetic identities.
- [ ] Review JWT verifier, middleware coverage, object-level tenant checks, and error handling.
- [ ] Complete independent security/privacy review before any real-person data.
- [ ] Keep the separate `jusoor` project, Render production, and production branch untouched.

No database change, user creation, membership provisioning, secret creation, route activation, deployment, or paid resource is authorized by this document.


## Live schema audit reconciliation — 2026-12-11

A read-only catalog audit of the approved development project `jusoor-dev`
(project ref `mvwngbgdjwwhfobfiudl`) found that the earlier proposed role name
and privilege assumptions do not match the deployed schema. This section
supersedes any conflicting role-name or privilege assumption above.

### Observed state (read-only; no database changes made)

- `public.organization_memberships` and `public.channel_bindings` both have
  RLS enabled and FORCE RLS enabled.
- `jusoor_identity_reader` exists as `NOLOGIN BYPASSRLS`.
- It has effective SELECT on both `organization_memberships` and
  `channel_bindings`; it has no write privileges on those tables.
- The existing gateway identity runtime documentation explicitly reserves this
  role for the combined membership/channel-binding resolver. It is therefore
  broader than the membership-only adapter in this plan.
- `jusoor_identity_reader` has no application LOGIN member. Catalog membership
  inspection showed only the administrative `postgres` role as its member.
  No dedicated application login/connection identity is configured.
- The only membership RLS policy currently present is for
  `authenticated` users reading their own membership. There is no policy for a
  backend membership-only role.
- `anon` has no effective SELECT on these identity tables. The
  `authenticated` role has SELECT on memberships, constrained by its
  self-membership policy.
- The existing `auth.uid()` implementation reads the transaction/session JWT
  subject setting. That setting is not, by itself, proof that the caller's JWT
  was verified.

### Corrected future design

Do **not** alter or repurpose `jusoor_identity_reader` as part of this
membership-directory integration. Doing so could break the separate gateway
identity resolver and would silently change an established database boundary.

If the humanitarian membership adapter is approved for a future live
connection, design a separate role, provisionally named
`jusoor_membership_reader`, with these properties:

1. `NOLOGIN NOBYPASSRLS`; it must not own the table or inherit writer,
   execution, channel-session, or gateway roles.
2. `USAGE` on schema `public` and SELECT only on
   `public.organization_memberships`; no access to `channel_bindings` or
   other tables.
3. A dedicated SELECT policy for that role with predicate
   `user_id = auth.uid()`, while keeping RLS enabled and forced.
4. A separately reviewed server LOGIN identity that can assume only this
   membership-reader role. It must not use `postgres`, `service_role`, or the
   existing gateway identity reader as its login.
5. The adapter/connection factory must explicitly enter the intended role
   transaction-locally, set the subject from the already-verified JWT, run the
   SELECT in that same transaction, and commit/rollback before returning a
   pooled connection.

The database currently has no dedicated application LOGIN identity for this
path. Do not create one, add a password, or store a secret until the user
separately approves the exact credential and secret-management approach.

### Code integration gap

`ReadOnlyMembershipDirectory` is unit-tested with fake DB-API connections only.
It sets the transaction-local subject and runs a parameterized SELECT, but it
does not issue a role switch. No production connection factory is implemented
or injected. Therefore the adapter is not ready to connect to the live
`jusoor-dev` database, and the passing CI checks do not establish live
authorization.

The separate `PostgresIdentityRepository` used by the gateway resolver also
relies on an injected connection factory. Its documentation requires a
dedicated identity reader, but no production connection factory is present.

### Required next checks before any activation

- Design and review a separate membership-only role and policy; do not reuse
  the existing gateway role.
- Add DB-API integration tests against an ephemeral PostgreSQL service using
  the actual `NOBYPASSRLS` role and verify own-user/other-user isolation,
  denial of writes, denial of unrelated-table reads, and role reset on pool
  reuse.
- Test connection commit/rollback and close behavior with the actual driver,
  not only fake context managers.
- Keep all live database changes, login creation, secret provisioning,
  application wiring, and deployment behind separate explicit approvals.

This audit amendment is documentation only. It does not change Supabase,
Render, Auth users, credentials, policies, grants, or deployments.
