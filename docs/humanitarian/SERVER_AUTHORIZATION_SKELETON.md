# Supabase Auth integration boundary

**Status:** implemented verifier and policy contracts with mocked unit tests only. No live Supabase connection, credentials, membership table, route middleware, or production use.

## Selected identity provider

Use Supabase Auth for user authentication. The API verifies access tokens against the project's asymmetric JWKS endpoint:

`https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`

The verifier accepts only ES256 and RS256, and checks signature, exact issuer, audience `authenticated`, required `sub/iss/aud/exp` claims, and a short clock-skew allowance. It rejects HS256 and tokens without a key ID. No JWT secret or service-role key is used.

Supabase documentation: [JWT verification](https://supabase.com/docs/guides/auth/jwts) and [signing keys](https://supabase.com/docs/guides/auth/signing-keys).

## Identity is not authorization

A verified JWT proves the subject identity only. It does **not** establish the Jusoor role or tenant. The application must load an active membership record from a trusted server-side directory using the verified `sub`. The role and tenant must never be trusted from request JSON, URL parameters, browser state, `user_metadata`, or unverified JWT fields. If no active membership exists, deny access.

The existing case authorization function then checks the membership role and compares its tenant ID with the tenant ID loaded from the requested case record.

## Files

- `jusoor_ai_engine/supabase_auth.py`: Supabase JWKS verifier.
- `jusoor_ai_engine/server_authorization.py`: verified subject -> trusted membership directory -> immutable principal -> role and object-level tenant checks.
- `tests/test_supabase_auth.py`: mocked tests for HTTPS project origin, JWKS URL, issuer, audience, required claims, supported algorithms, and HS256 rejection.
- `tests/test_server_authorization.py`: membership source, inactive membership, directory failures, tenant mismatch/IDOR, role restrictions, and forbidden high-impact actions.

## Not connected yet

A read-only DB-API membership adapter and mocked tests now exist in `jusoor_ai_engine/membership_directory.py`. An unapplied SQL/RLS draft is at `sql/humanitarian/jusoor_memberships_draft.sql`. Neither is connected to a live database: no connection factory, database credentials, schema, RLS policy, authentication middleware, protected route, signup/login screen, or Supabase project setting has been configured or changed. A project inventory check returned no accessible projects, so none was selected or modified.

Before route integration:
1. Confirm the exact development project and its Auth signing-key mode (asymmetric ES256/RS256).
2. Provision a dedicated database login out-of-band with SELECT-only privileges, no table ownership, and no BYPASSRLS; supply its connection factory only through a secret manager.
3. Review and apply the SQL draft only to the confirmed development project, then run live RLS, IDOR, inactive-membership, and tenant-isolation tests.
4. Integrate the adapter with the verified JWT subject only after those checks; mount authentication dependencies only after tests and security review, keeping existing demo routes separate.
5. Complete DPIA, safeguarding/partner mandate review, independent security testing, and explicit approval before any real-person data.

**Release decision: synthetic-only. No-go for real-person data or operational use.**
