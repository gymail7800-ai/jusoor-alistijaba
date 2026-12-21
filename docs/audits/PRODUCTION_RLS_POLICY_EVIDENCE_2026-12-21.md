# Production RLS policy evidence — 2026-12-21

## Scope and method
Read-only inspection of PostgreSQL catalog metadata in the Supabase production project. Queried information_schema.columns, information_schema.role_table_grants, and pg_policies for public.app_users, public.beneficiaries, and public.beneficiary_pii. No beneficiary, PII, or user rows were selected. No database objects, grants, policies, secrets, functions, or deployments were changed.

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

## Observed table-level grants

The catalog query returned these grants for anon and authenticated:
- public.beneficiaries: SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER.
- public.beneficiary_pii: anon: INSERT, REFERENCES, TRIGGER; authenticated: SELECT, INSERT, UPDATE, DELETE, REFERENCES, TRIGGER.
- public.app_users: SELECT, INSERT, UPDATE, DELETE, REFERENCES, TRIGGER for both anon and authenticated.

A follow-up read-only has_table_privilege query confirmed effective table privileges: anon and authenticated can SELECT, INSERT, UPDATE, DELETE, and TRUNCATE app_users and beneficiaries; authenticated can SELECT/INSERT/UPDATE/DELETE/TRUNCATE beneficiary_pii; anon can INSERT/DELETE/TRUNCATE beneficiary_pii but cannot SELECT or UPDATE it. TRUNCATE is not governed by row-level security. These are confirmed effective privileges for the two API roles, not merely reported grants. Column-level privilege details, grant options, and inherited role memberships were not separately enumerated. DELETE has no corresponding DELETE RLS policy in the observed policy list, so RLS ordinarily blocks row deletes, but TRUNCATE bypasses RLS and remains a serious privilege issue.

## Security implications
1. Public anonymous and authenticated clients can read every row and column exposed by the beneficiaries SELECT policy, subject to table grants. RLS itself imposes no row restriction.
2. Any authenticated user can read every row and column exposed by beneficiary_pii SELECT policy, subject to table grants. The policy has no membership, role, active-status, or organization predicate.
3. Anonymous and authenticated clients are permitted by RLS to insert into both beneficiary tables. This is not atomic and does not provide abuse controls or idempotency.
4. Any authenticated user is permitted by RLS to update beneficiary_pii rows and beneficiaries rows, subject to table grants. The policies do not enforce staff role or organization boundaries.
5. app_users self-select policy uses two possible auth identity columns. The staff authorization layer must resolve this safely and reject ambiguous matches. The insert policy permits pending rep/donor registration but does not itself establish approval.
6. The browser read of beneficiary_pii directly is a confirmed high-priority exposure path. A frontend-only change is insufficient while these policies remain broad.
7. Table-level grants appear broader than necessary, including TRUNCATE grants for anon on beneficiaries and app_users. Validate effective privileges before concluding exploitability or changing grants; never test destructive privileges against production.

## Required remediation sequence
1. Verify effective privileges read-only with has_table_privilege and has_column_privilege, and inspect role memberships/default privileges. Do not issue destructive test statements in production.
2. Implement server-side staff endpoints that verify the JWT, resolve exactly one app_users row, require is_active = true and the approved status, enforce an allowlisted role, and enforce organization/assignment scope. Return only fields required for the specific task.
3. Add synthetic HTTP tests for anonymous, unapproved, inactive, ambiguous identity, wrong role, wrong organization, and permitted staff cases.
4. Migrate every frontend reader and writer (registry, map, review, WhatsApp, export, offline queue) to the appropriate constrained endpoint. Never send the service-role key to the browser.
5. Implement the public registration endpoint with atomic writes, CAPTCHA, origin controls, durable rate limiting, idempotency, server-generated identifiers, bounded payload validation, and generic receipt.
6. Verify production compatibility and rollback plan. Then, in a separately reviewed production change, replace broad RLS policies with least-privilege policies and revoke obsolete direct table access only after all clients have migrated.
7. Re-run Supabase security advisors and HTTP authorization tests after the policy change.

## Explicit non-actions
- No production policy or grant was altered.
- No production beneficiary, beneficiary_pii, or app_users record was read.
- No production migration or Edge Function was deployed.
- This audit is evidence and sequencing guidance, not a completed remediation.

## Important limitations
Catalog inspection shows policy expressions and reported grants, not every function's behavior or all inherited/column-level privileges. Confirm effective privileges and function ownership separately before finalizing a production lockdown. Do not treat this report as proof that an endpoint is secure.


## Follow-up catalog verification (2026-12-21)

A second read-only pass checked schema privileges, column grants, role memberships, function definitions/EXECUTE, and default privileges:

- Both `anon` and `authenticated` have `USAGE` on `public`; neither has `CREATE`. Both also have `USAGE` on `auth`; neither has `CREATE`.
- Column-level grants are present across all columns of the three audited tables: 15 columns on `app_users`, 18 on `beneficiaries`, and 9 on `beneficiary_pii`. The observed column grants align with the broad table-level access already reported; they do not provide a hidden narrow-column boundary.
- Role-membership metadata shows `authenticator` and `supabase_realtime_admin` as members of both API roles; `postgres` is also a member with admin option. This is expected infrastructure context and is not evidence that an external client can assume those roles.
- The public-schema default ACL metadata includes default grants to `anon`, `authenticated`, and `service_role` for tables, sequences, and function EXECUTE, associated with both `postgres` and `supabase_admin` grantor entries. This is a future-object exposure concern: newly created public objects may inherit broad API-role privileges unless defaults are narrowed. Confirm the effective creator/owner path before altering defaults.
- `public.check_beneficiary_similarity(text,text,text)` is `SECURITY DEFINER`, pins `search_path=public`, and has EXECUTE available to both `anon` and `authenticated`. It compares submitted phone/name/camp values against beneficiary PII and can return a matching public reference. The browser's legacy call was removed in PR #93, but the database function remains callable at the database privilege layer. Do not revoke until all callers and compatibility are checked; plan to move it behind an authorized, rate-limited server boundary or remove it after migration.
- `public.is_app_admin()` is also `SECURITY DEFINER`, pins `search_path=public`, and is executable by both API roles. Its current body returns a boolean based on `auth.uid()` matching an active admin row. This is not itself a data-returning API, but it is privileged code and should remain narrowly scoped and reviewed.
- No production data rows were selected, and no production grants, policies, functions, defaults, secrets, or deployments were changed.

### Additional remediation requirements

1. Treat broad default ACLs as part of the lockdown: inspect object ownership and migration role, then set least-privilege defaults for future public tables, sequences, and functions. Do not blindly revoke defaults from infrastructure-owned objects.
2. Explicitly review every SECURITY DEFINER function in exposed schemas, its owner, fixed search_path, body, and EXECUTE grants. For `check_beneficiary_similarity`, remove public execution only after the application has a tested replacement and rollback.
3. Revoke unnecessary column/table privileges and TRUNCATE from API roles only in the coordinated production hardening migration after all direct clients are migrated. RLS does not protect against TRUNCATE.
4. Validate the final state using catalog queries (`has_table_privilege`, `has_column_privilege`, `has_function_privilege`), Supabase security advisors, and synthetic HTTP tests. Never probe destructive permissions in production.


## Exposed SECURITY DEFINER function inventory (metadata-only)

A read-only inventory of every `SECURITY DEFINER` function in the exposed `public` schema found nine functions. All are owned by `postgres`, and the privilege check reports EXECUTE available to both `anon` and `authenticated`:

- `check_beneficiary_similarity(text,text,text)`
- `is_app_admin()`
- `is_verified_portal_staff()`
- `notify_telegram()`
- `reply_displaced_request(text,text,text)`
- `rls_auto_enable()`
- `staff_review_displaced_request(uuid,text,text)`
- `submit_displaced_request(...)`
- `track_displaced_request(text,text)`

This is an inventory of callable privileged functions, not a conclusion that all nine are exploitable. Function bodies, trigger-only intended use, parameter validation, authorization checks, side effects, and secret handling must be reviewed individually before any EXECUTE revocation. In particular, public EXECUTE on notification, submission, staff-review, and tracking functions warrants immediate priority review. No function bodies containing operational values or secrets were copied into this report. No RPC was invoked and no production function privilege was changed.

### Function review gate

Before changing EXECUTE grants, map every function to its real browser/server caller, inspect the body and ownership, verify authentication and authorization inside the function (not only in the UI), identify trigger-only functions, and run synthetic tests in the development project. For functions that must remain callable, move them behind an appropriately authorized endpoint or grant EXECUTE only to the intended role. Review function-specific rate limits and idempotency for public intake/tracking, and ensure notification functions cannot be triggered by arbitrary callers.
