# Tenant Isolation Test — Jusoor V3

**Status:** synthetic PostgreSQL test only; not a production policy or a Supabase security certification.

## Coverage

The disposable CI fixture creates two synthetic users, two synthetic organizations, and one record per organization. It enables PostgreSQL Row Level Security and tests:

- Each user can read the record belonging to their own organization.
- Each user cannot see the other organization's record.
- A user cannot update another organization's record.
- A user cannot change their own row's organization to another tenant (`WITH CHECK`).
- A user can insert and delete a row in their own organization.
- Cross-tenant INSERT and DELETE are denied.
- The fixture fails if a cross-tenant row becomes visible, changes, or is created.

The fixture uses an emulated `auth.uid()` based on a synthetic request claim. It is not a replacement for validating Supabase JWT verification, PostgREST claim handling, actual project grants, or the production schema.

## Important limitations

- The test uses a disposable PostgreSQL 16 GitHub Actions service and synthetic values only.
- It does not inspect or modify the live Jusoor Supabase project.
- It does not prove that the live project has equivalent RLS policies.
- It does not validate Storage object policies, RPC/function execution, service-role bypass, cross-organization joins, or application endpoint authorization.
- The current role matrix and gateway policy remain design-level controls; the browser preview is not safe for real beneficiary data.

## Release gate

Do not move to public launch until equivalent negative and positive tests pass against an isolated Supabase environment that matches the reviewed target schema, and the production RLS/grants/function exposure audit is clean. Live database changes require a separately reviewed migration and explicit approval.


## Related membership lifecycle gate

The isolated PostgreSQL identity lifecycle suite also exercises the account state
machine. A new integration case verifies that:

- A failed audit insert rolls back an attempted activation or suspension.
- Invited memberships can be activated only through the invited-to-active transition.
- Suspended and revoked memberships cannot be reactivated through the writer adapter.
- The persisted status remains unchanged after a rejected transition.

This complements, but does not replace, the tenant RLS test above. It still uses
synthetic UUIDs and a disposable PostgreSQL service, not Supabase Auth or live
Jusoor membership records.
