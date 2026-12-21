# Production beneficiary access gate — 2026-12-21

**Status: AUDIT FINDINGS / IMPLEMENTATION BLOCKER — NO PRODUCTION CHANGES**

This note records a read-only inspection of production Supabase metadata and the current repository client paths. No beneficiary rows, PII values, auth users, secrets, policies, grants, functions, or production data were read or changed.

## Verified production findings

Project: `jusoor` (`qqblgfwujlvvngknaqow`).

### RLS policies and table privileges

RLS is enabled on `beneficiaries`, `beneficiary_pii`, and `app_users`, but the current policies are not restrictive enough:

- `beneficiaries`: `anon` and `authenticated` have SELECT, INSERT, and UPDATE policies whose predicates are `true`.
- `beneficiary_pii`: `anon` and `authenticated` have an INSERT policy with `WITH CHECK (true)`; `authenticated` has SELECT and UPDATE policies with `USING (true)`.
- The table ACLs also grant broad table operations to client roles (subject to RLS). RLS policies therefore remain the critical boundary.
- `app_users` has an own-or-admin SELECT policy and a pending-registration INSERT policy. The similarity function's service-role lookup of `app_users` is server-side and must continue to use trusted database state, never user metadata.

### Browser exposure path

The current client sync path in `assets/js/sync.js` selects up to 500 rows from both `beneficiaries` and `beneficiary_pii`, then builds a browser-side PII map. The current registration path in `assets/app.js` inserts both records directly from the browser. There is also a browser update path for beneficiary review status.

This means simply hiding registry UI or removing the duplicate-check RPC would not secure the underlying data. The client data-access architecture and the RLS policies must be changed together.

### Legacy similarity RPC

Production function `public.check_beneficiary_similarity(p_phone text, p_name text, p_camp text)` is `SECURITY DEFINER`, returns `(is_duplicate boolean, matched_ref text)`, and currently grants EXECUTE to `anon` and `authenticated` as well as server roles. It reads `beneficiary_pii.phone` and `beneficiary_pii.head_name` joined to `beneficiaries`.

Do not restore browser calls to this RPC. Do not revoke its existing grants until all dependent clients have been migrated and a compatibility plan has been verified.

## Repository / environment mismatch

- The current `beneficiary-similarity` Edge Function requires a valid Supabase user and exactly one active `app_users` identity with role `rep` or `admin`. It is therefore not a public-registration endpoint.
- The function currently has no durable server-side rate limiter.
- The linked `jusoor-dev` project does not contain `beneficiaries`, `beneficiary_pii`, or `app_users`; it cannot validate the current production registration schema or exercise the real similarity function safely.
- The browser code uses fields such as `beneficiary_ref`, while the inspected production table exposes `ref_code`; the registration/sync mapping needs explicit schema reconciliation before changing write paths.

## Required implementation sequence

1. **Build a safe development fixture.** Provision a separate isolated test schema/project with synthetic-only beneficiary and PII records, matching the verified production column contract. Never copy production beneficiary rows or PII into development.
2. **Define roles and workflows.** Separate public submission, authenticated field representative, reviewer, and administrator capabilities. Public users must never receive matched references, PII, or a query interface over existing records.
3. **Move PII reads and writes behind trusted server operations.** Replace browser-wide PII synchronization with least-privilege server endpoints that return only the minimum fields required for an authorized task. Public registration should submit a bounded payload and receive a non-enumerable receipt/status.
4. **Redesign RLS and grants as one coordinated migration.** Remove broad public reads/updates and broad authenticated PII reads/updates. Preserve only required public insert or server-mediated submission behavior after synthetic end-to-end tests prove the workflow. Add explicit role/organization/ownership checks for staff operations.
5. **Add durable abuse controls.** Implement atomic database-backed rate limits and request idempotency. Add a CAPTCHA/Turnstile gate for public submission before public rollout; keep its secret only in Supabase server secrets.
6. **Harden similarity checks.** Keep the matched reference server-side, return only a minimal result to authorized staff, and ensure public submissions are queued for human review without revealing whether a matching record exists.
7. **Verify before production.** Test anonymous registration, staff review, cross-role denial, PII non-disclosure, replay/rate-limit behavior, offline queue recovery, and rollback on synthetic data. Run Supabase security advisors and inspect the resulting policies/grants. Only then prepare a reviewed production migration.

## Explicitly not done

- No production RLS policy, table grant, function grant, schema, row, secret, or Edge Function was changed.
- No production PII or beneficiary record was queried.
- No Edge Function was deployed or connected to the public registration flow.
- No claim is made that the current public registration workflow is safe for broad public use.

## Acceptance criteria for the next implementation PR

- Anonymous clients cannot SELECT or UPDATE beneficiary or PII records.
- Authenticated users cannot read or mutate records outside their approved role and organization scope.
- PII is not synchronized into general-purpose browser state.
- Public submission does not reveal duplicate-match information.
- Staff similarity responses contain no matched reference or beneficiary PII.
- Rate limits are atomic, durable, and tested under concurrent requests.
- Synthetic end-to-end tests pass in a development environment that matches the production schema contract.
