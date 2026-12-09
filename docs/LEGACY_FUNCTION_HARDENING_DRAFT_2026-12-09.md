# Legacy Function Hardening — Draft Remediation Package

**Status: prepared for isolated testing only. Not applied to any Supabase project.**

## Files

- `supabase/drafts/20261209_harden_legacy_functions.sql` — proposed transaction for hardening the four function paths (the beneficiary similarity RPC is deliberately deferred) and moving the admin policy helper into a non-public schema.
- `supabase/drafts/verify_legacy_function_hardening.sql` — SQL assertions and metadata output to run only after applying the draft to a disposable/local test database.

## Design decisions

1. `public.check_beneficiary_similarity(text,text,text)` is **deferred from this stage**. The deployed/default-branch frontend currently calls it through browser RPC. Revoking that access now could break duplicate detection. First migrate the flow to a trusted server-side endpoint, smoke-test the replacement, then prepare a separate narrowly scoped ACL change.
2. `public.is_app_admin()` was referenced by two existing `app_users` RLS policies. Simply revoking authenticated execution would break those policies. The draft creates `private.is_app_admin()`, moves both policies to it, grants only authenticated execution on that private helper, then revokes access to the old public helper.
3. `notify_telegram()`, `rls_auto_enable()`, and `prevent_audit_events_mutation()` are trigger/event-trigger functions. The draft removes direct client/service-role EXECUTE grants while preserving the existing trigger bindings.
4. The draft pins function search paths to an empty path where appropriate. The functions use schema-qualified application objects; built-in PostgreSQL functions resolve from `pg_catalog`.
5. The files are under `supabase/drafts/`, not `supabase/migrations/`, to prevent accidental migration pickup.

## Mandatory preconditions

- Confirm `private` is not listed as an exposed schema in Supabase Data API settings.
- Verify the `app_users` policy definitions have not changed since the read-only inspection.
- Search all deployed client versions for direct RPC calls to `public.is_app_admin` and `public.check_beneficiary_similarity`. The default-branch `index.html` currently contains a direct similarity RPC call; the inspected development-branch `index.html` did not contain it.
- Verify the deployment role owns the created private helper and has the required table access.
- Back up schema, function ACLs, policies, triggers, and event-trigger bindings.
- Review `site_notifications` INSERT policies and the Telegram outbound HTTP side effect separately. This package does not prevent an authorized or mis-authorized INSERT from causing a Telegram request.
- Run on a disposable/local Supabase database first, then run the verification SQL and application smoke tests.

## Not included

- No table RLS or table GRANT changes. These remain high priority and require a complete per-table access model.
- No change to Auth leaked-password protection. This is a Dashboard Auth setting and needs an explicit configuration change plan.
- No move of `pg_net`. Extension relocation can affect function dependencies and should be a separately reviewed operation.
- No Storage policy or bucket changes.
- No ACL revocation for `check_beneficiary_similarity`; this is a separate migration gate after a server-side replacement is deployed and tested.
- No data changes, production SQL, or live application test.

## Verification status

The SQL package has been committed to the development branch and its contents must be reviewed. The verification script has **not** been executed against PostgreSQL/Supabase. No claim of successful remediation or passing RLS tests is made.
