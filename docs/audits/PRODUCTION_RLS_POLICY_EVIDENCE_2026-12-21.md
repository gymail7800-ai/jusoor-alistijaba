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


## Application RPC caller and function-body review (2026-12-21)

The default-branch code search and read-only production function-definition inspection establish the following direct dependencies and risks. No RPC was invoked.

### Direct browser callers

- `assets/js/portal-v2.js` calls `submit_displaced_request`, `track_displaced_request`, and `reply_displaced_request` directly through the public Supabase client.
- The same file calls `staff_review_displaced_request` after checking that a user session exists and reading the staff list. A session check in browser code is not authorization; the database function must enforce staff authorization itself.
- The portal UI calls the registration and tracking functions without a visible CAPTCHA or durable rate-limit integration in the inspected code. The submit function currently has no durable idempotency key in its signature.
- The browser's tracking-message renderer expects `sender` / `sender_role` and `text` / `message` / `body`, while the database function returns `sender_role` and `message_text`. This is a response-contract mismatch and may render message text as blank. Fix in a tested client/API contract change, not by widening the database response.

### Production function findings

- `submit_displaced_request(...)` is SECURITY DEFINER and checks consent, then inserts request, PII, family members, needs, and audit record in one function transaction. It generates a six-digit tracking code and four-digit PIN using PostgreSQL `random()`, hashes the PIN with `crypt`, and returns the plaintext credentials once. The inspected body has no explicit input-size/array bounds, durable rate limit, or idempotency control. Collision handling depends on database constraints and is not explicitly retried in the function.
- `track_displaced_request(code,pin)` verifies the PIN hash and returns request status, location, and message history. The function body has no explicit attempt throttling or durable lockout. Its SECURITY DEFINER role makes strong credential entropy, abuse controls, and generic failure behavior especially important.
- `reply_displaced_request(code,pin,message)` verifies the same tracking credentials and inserts an applicant message, then updates the request timestamp. It has no explicit message length bound or attempt throttling in the inspected body.
- `staff_review_displaced_request(id,status,note)` calls `is_verified_portal_staff()`, then updates the request status and audit log. The body does not visibly allowlist `p_new_status`, bound `p_note`, or constrain the request by reviewer organization/assignment. The helper accepts admin/reviewer role and checks a verified flag or active+status fallback, but does not visibly enforce organization scope. These are high-priority authorization/business-rule checks.
- `is_verified_portal_staff()` is SECURITY DEFINER and uses `search_path=public`. It accepts a row where one of several identity fields matches `auth.uid()`, with role admin/reviewer and either a verified flag or active+status. The multiple identity columns need ambiguity handling; this body uses EXISTS and does not reject multiple matching rows.

### Immediate remediation order

1. Add staff-review server-side invariants first: strict status allowlist, bounded notes, one canonical unambiguous verified staff identity, and organization/assignment scope. Test unauthorized and cross-organization attempts using synthetic identities.
2. Add durable throttling and abuse controls to tracking, reply, and submission. Use cryptographically secure tracking credentials with sufficient entropy, constant-time-safe verification where supported, and generic failures. Add payload bounds and idempotency for submission.
3. Fix the tracking message response contract and test the public portal end-to-end against a synthetic database.
4. Keep public registration/tracking/reply EXECUTE only where required, and retain no direct browser access to staff review unless the function's internal authorization is fully tested. Review all remaining SECURITY DEFINER bodies and trigger/event-trigger bindings before any ACL change.
5. Do not apply the existing legacy hardening draft to production: it is explicitly isolated-test-only and does not cover these portal functions or broad table grants.

No production grants, policies, functions, rows, secrets, or deployments were changed during this review.


## Trigger binding and ACL interpretation correction (2026-12-21)

A further read-only catalog pass clarified an important distinction in the nine-function inventory:

- `public.rls_auto_enable()` is bound to the enabled event trigger `ensure_rls` on `ddl_command_end`. Its EXECUTE ACL being available to API roles does not make it an ordinary callable RPC; PostgreSQL event-trigger functions cannot be invoked as normal SQL functions. Treat it as a DDL event hook and review its owner/search_path/behavior separately.
- `public.notify_telegram()` is bound to the enabled row trigger `trg_notify_telegram`. Its EXECUTE ACL likewise does not make it an ordinary client RPC; it runs through its trigger binding. Review which table events fire it and verify that only authorized table writes can cause notifications.
- The other exposed SECURITY DEFINER functions are ordinary function signatures in the public schema. Their effective EXECUTE access must be evaluated individually. In particular, `staff_review_displaced_request` does perform an internal staff check, but its current body still lacks visible status allowlisting, note bounds, and organization/assignment scope. The browser session check is not a substitute for these database-side invariants.
- `is_app_admin()` and `is_verified_portal_staff()` return authorization booleans and are helpers, not data-returning endpoints. Their public EXECUTE exposure should still be narrowed to intended callers where compatible, but the direct data-exposure risk differs from the registration/tracking/reply RPCs.

The public schema privilege check confirms `anon` and `authenticated` have USAGE but not CREATE. Default ACL catalog rows were separately confirmed for both `postgres` and `supabase_admin` in schema `public`: default EXECUTE is granted to `anon`, `authenticated`, and `service_role` for functions; default table privileges include broad DML/TRUNCATE-style rights for those roles; default sequence privileges include read/use rights. This confirms a broad future-object default ACL concern for objects created under those owners. It does not establish which owner will create every future object; migration and deployment role ownership must be verified before changing defaults.

### CI verification

For the latest PR #110 head commit `1dcc6ad6ff09640402166445a635a09a4b43b1f9`, GitHub Actions reported:
- `فحص الملفات`: completed, success (run 50812273561).
- `Check HTML JS`: completed, success (run 50812273484).

These checks validate repository checks only. They do not validate production database authorization or function behavior. PR #110 remains a documentation-only draft; no production data, grants, policies, functions, secrets, or deployments were changed in this follow-up.


## Development fixture isolation check (2026-12-21)

Read-only catalog checks were also run against the separate `jusoor-dev` project (`mvwngbgdjwwhfobfiudl`), without selecting synthetic table rows:

- `jusoor_registration_contract_test`: `anon` and `authenticated` have no schema USAGE or CREATE; the test tables have no effective table privileges for either API role. `service_role` has schema USAGE and table privileges for the harness.
- `jusoor_security_test`: `anon` has no schema USAGE; `authenticated` has schema USAGE but only SELECT on the three beneficiary/app-user fixture tables, with RLS enabled. The rate-limit and idempotency fixture tables have RLS disabled but no effective table privileges for `anon` or `authenticated`; service-role access is for the isolated harness.
- These findings support the current separation between public API roles and the service-side synthetic registration harness. They do not prove that the Edge Function or HTTP path is deployed or end-to-end tested, and they do not authorize exposing either private schema through the Data API.
- The development fixture schemas remain separate from production. No production object or data was touched, and no development privileges were changed in this pass.

The development check confirms that the private test schemas are not generally available to anonymous clients. Keep the schemas unexposed and preserve these privilege boundaries when adding integration tests.


## Direct function-body verification (2026-12-21)

The exact definitions of the production portal functions were fetched from PostgreSQL catalogs (definitions only; no application rows were read):

- `submit_displaced_request(...)` is SECURITY DEFINER with `search_path=public, extensions`. It checks consent, generates a six-digit tracking code and four-digit PIN using PostgreSQL `random()`, writes the request, PII, family members, needs, and audit event in one function transaction, and returns the tracking code and PIN. The inspected body has no explicit field-length limits, JSON array count limits, durable rate-limit check, or idempotency key. Database uniqueness constraints may still reject collisions, but the function contains no collision retry. The low-entropy credentials and missing throttling are high-priority risks for a public endpoint.
- `staff_review_displaced_request(uuid,text,text)` checks `is_verified_portal_staff()`, fetches the old status, then updates the request and audit log. It does not visibly validate a transition allowlist, note length, or organization/assignment scope. It sets `assigned_reviewer_id=auth.uid()` during the update but does not first require that the request belongs to the caller's organization or assignment.
- `is_verified_portal_staff()` accepts any matching `app_users` row with admin/reviewer role and either a verified flag or an active+status fallback. It checks multiple possible identity columns via an EXISTS expression, so it does not reject ambiguous multiple-row identity matches.
- `is_app_admin()` checks either `auth_uid` or `auth_user_id`, admin role, and active status. It is a boolean helper, not a record-returning endpoint; nevertheless, canonical identity mapping and ambiguity rejection should be made consistent across authorization helpers.
- The catalog query did not return definitions for the requested tracking/reply signatures in this pass, so their previously documented behavior remains based on the earlier audit. Do not infer a fresh function-body verification for those signatures from this query.

### Required safe implementation sequence

1. In a new development-only migration, implement a canonical staff-identity resolver that returns exactly one active, approved staff row for `auth.uid()`; reject zero or multiple matches.
2. Add an explicit allowed transition set and bounded note/message lengths to staff review. Derive organization scope from the resolved staff row and require the request's organization/assignment to match. Preserve admin exceptions only when explicitly defined and tested.
3. For public submission, add strict server-side input/JSON bounds, durable rate limiting, idempotency, and cryptographically secure tracking credentials with a sufficient entropy budget. Keep credential verification failures generic.
4. Add synthetic integration tests for unauthorized, pending, ambiguous identity, wrong organization, invalid transition, oversized note, repeated submission, throttling, and rollback.
5. Only after those tests pass should a separately reviewed production migration be prepared. Do not change production ACLs or deploy the new function during this audit phase.

No production functions, grants, policies, rows, secrets, or deployments were changed.
