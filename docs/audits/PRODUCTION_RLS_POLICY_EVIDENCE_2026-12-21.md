# Production RLS policy evidence — 2026-12-21

## Scope and method
Read-only inspection of PostgreSQL catalog metadata in the Supabase production project. Queried information_schema.columns and pg_policies only for public.app_users, public.beneficiaries, and public.beneficiary_pii. No beneficiary, PII, or user rows were selected. No database objects, grants, policies, secrets, functions, or deployments were changed.

## Observed app_users schema
Columns relevant to authorization:
- id uuid (primary identity row)
- auth_user_id uuid nullable
- auth_uid uuid nullable
- role text NOT NULL
- organization_id uuid nullable
- is_active boolean NOT NULL DEFAULT true
- status text nullable DEFAULT 'pending'
- email, full_name, phone, org_name, gov, metadata, created_at, updated_at

The presence of both auth_user_id and auth_uid means an authorization implementation must resolve the canonical identity deliberately. It must not accept a user ID, role, active flag, or organization ID supplied by the browser. Membership must be derived from the verified JWT subject and a single unambiguous active app_users row. Ambiguous or duplicate membership matches must fail closed. The allowed staff roles and organization assignment rules require explicit confirmation from existing application policy; do not infer that every rep/donor/admin can access every beneficiary.

## Observed RLS policies

### public.beneficiaries
- SELECT: roles anon and authenticated; USING (true).
- INSERT: roles anon and authenticated; WITH CHECK (true).
- UPDATE: roles anon and authenticated; USING (true), WITH CHECK (true).

### public.beneficiary_pii
- INSERT: roles anon and authenticated; WITH CHECK (true).
- SELECT: authenticated; USING (true).
- UPDATE: authenticated; USING (true), WITH CHECK (true).

### public.app_users
- INSERT: anon and authenticated; WITH CHECK status = 'pending' AND role in ('rep','donor').
- SELECT: authenticated; USING auth.uid() = auth_uid OR auth.uid() = auth_user_id OR is_app_admin().
- UPDATE: authenticated; USING is_app_admin(), WITH CHECK is_app_admin().

## Security implications
1. Public anonymous and authenticated clients can read every row and column exposed by the beneficiaries SELECT policy, subject to table grants. RLS itself imposes no row restriction.
2. Any authenticated user can read every row and column exposed by beneficiary_pii SELECT policy, subject to table grants. The policy has no membership, role, active-status, or organization predicate.
3. Anonymous and authenticated clients are permitted by RLS to insert into both beneficiary tables. This is not atomic and does not provide abuse controls or idempotency.
4. Any authenticated user is permitted by RLS to update beneficiary_pii rows and beneficiaries rows, subject to table grants. The policies do not enforce staff role or organization boundaries.
5. app_users self-select policy uses two possible auth identity columns. The staff authorization layer must resolve this safely and reject ambiguous matches. The insert policy permits pending rep/donor registration but does not itself establish approval.
6. The earlier repository finding that the browser reads beneficiary_pii directly is therefore a confirmed high-priority exposure path. A frontend-only change is insufficient while these policies remain broad.

## Required remediation sequence
1. Implement server-side staff endpoints that verify the JWT, resolve exactly one app_users row, require is_active = true and the approved status, enforce an allowlisted role, and enforce organization/assignment scope. Return only fields required for the specific task.
2. Add synthetic HTTP tests for anonymous, unapproved, inactive, ambiguous identity, wrong role, wrong organization, and permitted staff cases.
3. Migrate every frontend reader and writer (registry, map, review, WhatsApp, export, offline queue) to the appropriate constrained endpoint. Never send the service-role key to the browser.
4. Implement the public registration endpoint with atomic writes, CAPTCHA, origin controls, durable rate limiting, idempotency, server-generated identifiers, bounded payload validation, and generic receipt.
5. Verify production compatibility and rollback plan. Then, in a separately reviewed production change, replace broad RLS policies with least-privilege policies and revoke obsolete direct table access only after all clients have migrated.
6. Re-run Supabase security advisors and HTTP authorization tests after the policy change.

## Explicit non-actions
- No production policy was altered.
- No production beneficiary, beneficiary_pii, or app_users record was read.
- No production migration or Edge Function was deployed.
- This audit is evidence and sequencing guidance, not a completed remediation.

## Important limitations
Catalog inspection shows policy expressions, not the effective table/column grants or every function's behavior. Confirm grants and function ownership separately before finalizing a production lockdown. Do not treat this report as proof that an endpoint is secure.
