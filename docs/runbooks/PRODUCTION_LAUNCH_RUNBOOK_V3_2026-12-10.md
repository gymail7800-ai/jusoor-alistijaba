# Production Launch Runbook V3 — 2026-12-10

**Status: release-blocking plan; documentation only. No production changes authorized or performed.**

## 1. Decision

Jusoor V3 is **NO-GO for public launch** until every P0 gate below is proven in an isolated environment and the owner signs the release record. A green GitHub Actions run proves only the checks in that workflow; it does not prove Supabase Auth, live RLS, backups, hosting, channel services, or production readiness.

Current safe baseline:
- Work only on `jusoor-v3-development`.
- Keep `main`, the current hosted site, and the legacy Supabase project unchanged.
- Do not accept real beneficiary records, PII, exact GPS, financial commitments, or supplier documents in the preview.
- Existing SQL under `supabase/drafts/` is not a migration and must not be applied to the legacy project.
- Do not create paid infrastructure or a new Supabase project without explicit approval.

## 2. Release-blocking findings already documented

1. The legacy Supabase project has broad `anon` / `authenticated` RLS policies on operational and beneficiary-related tables. RLS being enabled is not sufficient if policies permit broad access.
2. Several public-schema `SECURITY DEFINER` functions are callable through the Data API; the similarity RPC can query beneficiary-related data. Its client call path must be replaced and tested before revoking it.
3. Auth leaked-password protection was reported disabled. This is a Dashboard Auth setting and is not fixed by SQL.
4. The V3 browser UI currently has demo/localStorage authentication and client-side role checks. This is not real authentication or server-side authorization.
5. Identity, approval, channel linking/session, queue, and worker code are currently contracts/adapters or unmounted routes. Passing unit/ephemeral PostgreSQL tests does not make them live services.
6. CrewAI and LangBot are not yet deployed or connected to a production-safe dispatcher.
7. Backup/restore, operational alerting, incident response, and independent security acceptance remain unproven.

Source reports:
- `docs/LEGACY_SUPABASE_RLS_AUDIT_2026-12-09.md`
- `docs/LEGACY_SUPABASE_FUNCTIONS_STORAGE_AUDIT_2026-12-09.md`
- `docs/LEGACY_FUNCTION_HARDENING_DRAFT_2026-12-09.md`
- `docs/RELEASE_GATES_V3.md`

## 3. Safe release sequence

### Phase 0 — Freeze and preserve

- Freeze production-facing changes and retain the current `main` commit as the known baseline.
- Record current hosting configuration, domain/DNS, GitHub Pages settings, Supabase project reference, Auth settings, deployed Edge Functions, schema migration history, RLS policies, grants, function definitions, triggers, Storage buckets/policies, and environment variable *names* (never values).
- Take a provider-supported backup/export of schema and required data only through an approved secure process. Never export beneficiary data into GitHub artifacts, issue comments, chat, or CI logs.
- Verify restore into a separate isolated target. A backup that has not been restored successfully is not a proven recovery plan.
- Keep secrets out of repository, browser bundles, test fixtures, and logs.

**Stop condition:** if a recoverable backup and isolated restore cannot be demonstrated, do not alter the legacy project.

### Phase 1 — Isolated target and schema reconciliation

- Select a disposable/local or separately approved Supabase environment. Do not create a paid project or upgrade a plan without explicit approval.
- Compare the actual target schema with every draft assumption, especially `public.organizations(id uuid)`, `auth.users(id)`, existing `app_users` columns/policies, function signatures/owners, triggers, and role grants.
- Run `supabase/drafts/20261210_readonly_launch_preflight.sql` against the isolated target first. It emits catalog metadata only; it does not inspect beneficiary rows or secret values.
- Resolve all schema mismatches before writing a migration. Do not guess table/column names or use `CREATE TABLE IF NOT EXISTS` as a substitute for schema reconciliation.
- Keep identity, channel, approval, inbox, session and legacy-hardening drafts as separately reviewable migration units.

### Phase 2 — Authentication and authorization

- Replace localStorage/demo credentials with Supabase Auth sessions. The browser must never decide its own role.
- Derive subject from a verified JWT and role/organization membership from server-side records. Never authorize from user-editable `user_metadata` or client-supplied role, actor, owner, or organization claims.
- Implement per-table, per-operation policies. For UPDATE, prove both `USING` and `WITH CHECK`; test SELECT/INSERT/UPDATE/DELETE independently.
- Test anonymous denial, same-tenant access, cross-tenant denial, role boundaries, revoked/suspended membership, direct API calls, and attempts to alter role or tenant identifiers.
- Keep PII unavailable to public users and roles without a documented need. Use synthetic fixtures only.
- Configure leaked-password protection, email confirmation, password recovery, session expiry, MFA requirements for privileged users, and Auth rate limits in the isolated environment; document exact settings and owner approval before production changes.

### Phase 3 — Legacy exposure remediation

- First migrate the default-branch similarity RPC caller to the reviewed server-side Edge Function path; test the existing UI behavior without returning PII.
- Only after the replacement is deployed and verified in isolation, prepare a separate ACL migration to remove browser EXECUTE from the old similarity RPC.
- Review and harden each SECURITY DEFINER function individually: owner, fixed trusted search_path, fully qualified references, input validation, minimal output, and exact EXECUTE grants.
- Review the Telegram notification trigger and its outbound destination separately. Do not let browser-controlled notification inserts trigger arbitrary outbound requests.
- Reconcile all table grants in addition to RLS policies. RLS is not a substitute for least-privilege SQL grants.
- Keep Storage disabled unless a real use case, tenant-scoped object path, upload validation, and per-operation policies have been tested.

### Phase 4 — Runtime integration

- Mount only the reviewed authentication, membership, approval, channel-link and session routes behind a single trusted application host.
- Use dedicated server-only database login roles. Never expose BYPASSRLS roles, writer credentials, service-role keys, HMAC secrets, bot tokens, or JWT signing material to browsers, agents, CI logs, or users.
- Provision and rotate HMAC keys through an approved secret manager; document key IDs, rotation, rebind and outstanding challenge/approval invalidation.
- Connect LangBot only after webhook signature, replay protection, durable inbox, private-chat restriction, membership/session re-check and rate limits are operational.
- Connect CrewAI only through the gateway. Agents receive minimized, authorized context; they cannot approve their own actions, write directly to beneficiary tables, or trigger money movement.
- Human approval must bind the exact action intent and be idempotent with operation outcome reconciliation before any external side effect.
- The development branch now contains a transactional approval-to-outbox adapter, lease-based worker primitives, an unmounted requester-scoped status API, and synthetic PostgreSQL tests for rollback, retries, concurrent claims, stale leases, and ambiguous outcomes. These are not mounted or connected to a real external action handler.
- Do not enable a downstream handler until it enforces the stable idempotency key at the external effect boundary and can reconcile `unknown` outcomes. A database outbox alone does not guarantee exactly-once external effects.
- Start with read-only / draft-only agent actions. No automated funding, payments, supplier commitments, beneficiary notification, or irreversible delivery status changes in the first release.

### Phase 5 — Operational acceptance

- Demonstrate tested backup and restore, monitoring/alerts, error handling, rate limits, audit immutability, retention/deletion, incident response, and emergency access revocation.
- Test mobile layouts and low-bandwidth/interrupted connectivity on representative Android browsers.
- Complete synthetic end-to-end workflows for each role, including denial paths and two separate organizations.
- Obtain an independent security review and owner sign-off.
- Publish user-facing privacy notice, consent, data retention, complaint/contact, safeguarding and incident-reporting procedures.
- Define support ownership and a rollback/maintenance window.

### Phase 6 — Controlled rollout

1. Internal team only, synthetic data.
2. Small invited pilot, minimum necessary real data only after P0 gates and legal/safeguarding approval.
3. Monitor errors, access denials, queue age, failed jobs, Auth abuse, and support reports.
4. Expand gradually only after pilot acceptance.
5. Public launch only after the owner signs the release record and every release gate is green.

## 4. Rollback and recovery

- Before every approved production migration: capture a fresh recovery point, record the exact deployed commit and migration ID, and have a tested restore destination.
- Prefer a forward-fix migration for additive/compatible changes. Do not promise that arbitrary DDL can be rolled back safely.
- For destructive or data-transforming changes, require a separately reviewed reversal/compensation plan and a restore rehearsal.
- If access control behaves unexpectedly: stop rollout, disable the affected application route/feature at the host, preserve logs/metadata, revoke affected sessions/credentials if warranted, and restore only into a controlled recovery target.
- Do not blindly restore over production; first reconcile writes since the recovery point and obtain explicit owner approval.
- Keep the old production UI and database untouched until cutover is explicitly approved.

## 5. Release record template

| Gate | Evidence required | Status |
|---|---|---|
| Isolated environment | Environment identity, schema comparison, no paid resource without approval | BLOCKED |
| Backup and restore | Timestamped backup + successful restore rehearsal | BLOCKED |
| Auth | Real Supabase Auth, verified JWT, recovery/session/MFA settings | BLOCKED |
| RLS and grants | Per-table/per-operation tests across roles and tenants | BLOCKED |
| PII and privacy | Data minimization, consent, retention, access review | BLOCKED |
| Legacy functions | Dependency review, hardened grants/search_path, isolated tests | BLOCKED |
| Similarity endpoint | Server-side replacement verified; old RPC safely retired | BLOCKED |
| Runtime | Mounted routes, secrets, LangBot/CrewAI gateway tests | BLOCKED |
| Operations | Monitoring, incident plan, support, restore, low-bandwidth tests | BLOCKED |
| Independent review | Written security acceptance | BLOCKED |
| Owner approval | Explicit production change-window approval | BLOCKED |

## 6. Explicit non-actions for this work

- No SQL was executed against the current Supabase project.
- No Auth setting, RLS policy, grant, function, trigger, secret, Edge Function, Storage bucket, or production data was changed.
- No Supabase project/branch or paid resource was created.
- No workflow was deployed or enabled.
- No branch was merged; `main` and production hosting remain untouched.
- No real beneficiary data was read or used.

**Current decision: NO-GO for public launch. Proceed only through isolated, evidence-backed gates.**
