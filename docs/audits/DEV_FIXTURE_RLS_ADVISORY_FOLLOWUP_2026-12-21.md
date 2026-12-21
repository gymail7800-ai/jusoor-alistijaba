# Dev synthetic fixture RLS advisory follow-up — 2026-12-21

## Scope

Read-only follow-up against Supabase project `jusoor-dev` (`mvwngbgdjwwhfobfiudl`). No production project was queried or modified. No beneficiary records were read; only table metadata and PostgreSQL privilege metadata were inspected.

## Advisory observed

Supabase `list_tables` reported `rls_disabled` for:

- `jusoor_security_test.submission_idempotency`
- `jusoor_security_test.rate_limit_buckets`

Both tables are private synthetic test infrastructure. The advisory recommends enabling RLS, but no automatic remediation was applied because enabling RLS without a deliberate service-role access policy could break the harness.

## Privilege verification

A read-only query of schema and table privileges confirmed for both tables:

- RLS is currently disabled.
- `anon` has no schema USAGE and no table SELECT/INSERT privilege.
- `authenticated` has no schema USAGE and no table SELECT/INSERT privilege.
- `service_role` has table SELECT/INSERT privileges.
- The ACL lists only `postgres` and `service_role` as table grantees.

The separate `jusoor_registration_contract_test` schema tables have RLS enabled, no schema USAGE or table SELECT/INSERT for `anon` or `authenticated`, and service-role table access.

## Interpretation

The current ACL and schema-privilege state prevents the public Supabase client roles from accessing these two tables through ordinary Data API privileges. However, disabled RLS remains a defense-in-depth gap: a later schema grant could make rows reachable without an RLS policy. The advisory is therefore valid and should remain tracked, but the current metadata does not show anonymous or authenticated access.

## Safe remediation proposal — not executed

Before enabling RLS, add and test an explicit policy model that preserves only the intended trusted service-role access. Verify the service role's bypass-RLS behavior and test denied access for anon/authenticated. Do not create broad policies such as `USING (true)`. Then enable RLS on both tables and rerun the privilege and access tests.

This change is intentionally not performed in this documentation-only PR.

## Release boundary

- No SQL or migration was applied.
- No production project was touched.
- No fixture data was read or changed.
- No registration lifecycle or public API decision was made.
