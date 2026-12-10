# Legacy Supabase Functions and Storage Audit — 2026-12-09

## Scope and safety

Read-only metadata inspection of Supabase project `jusoor` (`qqblgfwujlvvngknaqow`) on 2026-12-09. No beneficiary rows, PII values, secrets, bot settings, or message contents were read. No SQL changes, grants, revokes, migrations, deployments, or data mutations were performed.

This report supplements:
- `docs/LEGACY_SUPABASE_RLS_AUDIT_2026-12-09.md`
- `docs/TENANT_ISOLATION_DESIGN_V3.md`
- `supabase/tests/README.md`

## Findings

### P0 — Public execution grants on privileged application functions

Catalog ACL inspection found the following `SECURITY DEFINER` functions in `public` with EXECUTE grants for `PUBLIC`, `anon`, and/or `authenticated`:

| Function | Observed grants | Risk / required review |
|---|---|---|
| `check_beneficiary_similarity(text,text,text)` | `anon`, `authenticated`, `service_role`, `postgres` | Function queries `beneficiary_pii` and `beneficiaries` using caller-supplied phone/name/camp and returns a matched beneficiary reference. This can become a PII-backed enumeration/oracle endpoint. Remove public-client execution; redesign as a narrowly authenticated server-side operation with strict rate limits and minimal output. |
| `is_app_admin()` | `PUBLIC`, `anon`, `authenticated`, `service_role`, `postgres` | Returns an admin-status boolean. This is an authorization oracle and should not be relied on as a security boundary. Restrict execution and replace legacy role checks with trusted membership authorization. |
| `notify_telegram()` | `PUBLIC`, `anon`, `authenticated`, `service_role`, `postgres` | Trigger function performs an outbound HTTP request using values from `bot_settings`. It is attached to an INSERT trigger on `site_notifications`. Keep it trigger-only and remove unnecessary direct EXECUTE grants. Verify the notification insert path is tightly authorized and outbound destination/key are protected. |
| `rls_auto_enable()` | `PUBLIC`, `anon`, `authenticated`, `service_role`, `postgres` | Event-trigger function intended to enable RLS for new public tables. It is not a substitute for per-table policies and should not have public-client execution grants. Confirm the event trigger binding and restrict execution to the database owner/administrator. |

Supabase Security Issues independently confirmed that all four functions are callable through PostgREST RPC by `anon` and `authenticated`, including the trigger-returning and event-trigger functions. This is confirmed exposure, not merely a theoretical ACL concern. Remove public-client EXECUTE grants after dependency review.

### P0 — Sensitive function search_path configuration

The application functions `check_beneficiary_similarity`, `is_app_admin`, and `notify_telegram` use `search_path = public`. Because they run as SECURITY DEFINER, this configuration needs hardening. Prefer a trusted fixed search path (for example `pg_catalog` plus only required trusted schemas), fully qualify referenced objects, and ensure untrusted roles cannot create objects in any schema on the path. Re-test behavior before deployment.

### P0 — Storage policy inventory is empty

The metadata query found no explicit policies in `storage` and no configured bucket rows in `storage.buckets` at the time of inspection. This does not establish that storage is used or unused by the application. If files are introduced later, require bucket-specific policies, tenant-scoped object paths, and tests for cross-organization read/write denial before enabling uploads.

### P1 — Outbound Telegram side effect

A trigger named `trg_notify_telegram` runs after INSERT on `public.site_notifications` and invokes `notify_telegram()`. The function reads its endpoint and broadcast key from `bot_settings`, then sends a request through `net.http_post`. Values were not read. Review who can insert notifications, validate/allowlist the destination, prevent client-controlled payload abuse, and ensure secrets are never returned to clients or logs.

### P1 — Audit mutation guard

A trigger named `trg_audit_events_append_only` invokes `prevent_audit_events_mutation()` before UPDATE or DELETE on `audit_events`. Prior security findings noted a mutable `search_path` on that function. Harden its search path and fully qualify references; verify that the append-only control cannot be bypassed by privileged application paths.

### P1 — Broad table grants remain a separate exposure layer

The earlier audit identified broad `anon`/`authenticated` table grants on business tables. RLS policies and SQL privileges are separate controls: a restrictive RLS policy does not justify unnecessary table-level INSERT/UPDATE/DELETE/TRUNCATE grants. Review grants table-by-table and privilege-by-privilege after the application access model is finalized.

### Additional Supabase security lint results (2026-12-09)

The live Supabase security check independently reported:
- Four `SECURITY DEFINER` functions callable by both `anon` and `authenticated` through PostgREST RPC (matching the ACL findings above).
- Leaked-password protection disabled in Supabase Auth.
- `pg_net` installed in the `public` schema.
- `public.prevent_audit_events_mutation()` has a mutable `search_path`.

These are lint findings, not proof that an attacker has exploited the project. They require a reviewed remediation plan. Auth settings and extension placement were not changed.

## Required remediation sequence (not executed)

1. Snapshot current schema, ACLs, policies, triggers, and function definitions in a controlled migration review.
2. Identify every caller of the four application functions and the notification trigger before changing grants.
3. Prepare a reviewed migration that removes `PUBLIC`/`anon`/`authenticated` EXECUTE where not explicitly required; retain only narrowly justified server-side roles.
4. Harden SECURITY DEFINER functions with trusted search paths, schema-qualified names, minimal returned data, and explicit authorization checks.
5. Review `site_notifications` INSERT authorization and Telegram destination validation.
6. Reconcile Storage usage. If no storage use is intended, keep it unused; otherwise design tenant-scoped policies before creating buckets.
7. Build and run isolated PostgreSQL/Supabase tests using synthetic identities and two organizations. Test anonymous denial, cross-tenant denial, function invocation restrictions, trigger side effects, and storage isolation.
8. Re-run Supabase security checks and verify the deployed schema/ACL state only after an explicitly approved change window.

## Verification limits

- This was a catalog/metadata inspection, not an exploit test.
- No authenticated or anonymous HTTP/RPC requests were sent.
- No storage objects or beneficiary data were accessed.
- No migration was applied and no RLS behavior was changed or proven.
- The findings describe the project metadata observed on 2026-12-09 and may change later.

## Status

**Audit report only — no remediation applied. Production remains unchanged by this work.**
