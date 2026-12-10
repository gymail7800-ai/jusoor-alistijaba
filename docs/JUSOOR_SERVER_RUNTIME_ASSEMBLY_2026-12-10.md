# Jusoor private server runtime assembly — 2026-12-10

## Scope

The development branch now contains an explicit composition root at
`services/ai-engine/jusoor_ai_engine/server_runtime.py`.

It composes the existing identity reader, identity lifecycle writer, human
approval service, execution authorization guard, durable outbox worker, and
requester-scoped execution status reader. It also creates one shared Supabase
JWT verifier for identity resolution and the internal approval/status API.

## Fail-closed connection capabilities

The host must inject six distinct connection factories. Each opened connection
is checked using PostgreSQL `SELECT current_user` before a repository receives it:

| Capability | Required effective role |
| --- | --- |
| identity_reader | jusoor_identity_reader |
| identity_writer | jusoor_identity_writer |
| approval_service | jusoor_approval_service |
| execution_authorizer | jusoor_execution_authorizer |
| execution_worker | jusoor_execution_worker |
| execution_reader | jusoor_execution_reader |

A role mismatch closes the connection and fails the operation. The connector
must supply secure TLS, retrieve credentials from a server-side secret manager,
and perform any approved `SET ROLE` operation. The composition root does not
create login roles, passwords, DSNs, pools, or secret-manager entries.

## Explicit injection requirements

- HTTPS Supabase Auth issuer.
- Hardened JWKS fetch callback.
- Separate actor-hash and approval-digest keys (at least 32 bytes each).
- Trusted channel ownership proof verifier.
- Trusted record-access callback for record-scoped execution authorization.
- Six distinct role-specific connection factories.

No values are loaded from environment variables or browser/channel payloads.
No database connection or network request is made during composition.

## Mounting boundary

Calling `build_jusoor_server_runtime` only constructs service objects.
It does not start a listener or mount any route. The host must explicitly call
`runtime.create_internal_api_app()` to construct the private approval/status
ASGI app, then place it behind private ingress and deployment controls.
Channel ingress, public routes, and documentation endpoints are not mounted.

## Verification

The gateway foundation CI job now includes synthetic tests for:

- runtime composition without opening a connection;
- explicit-only construction of internal approval/status routes;
- rejection of reused capability factories;
- rejection and closure of a connection with the wrong effective role.

The existing adapter integration tests continue to run against ephemeral
PostgreSQL 16 with synthetic identities and the six dedicated NOLOGIN roles.

## Not performed

- No production or development Supabase credentials were created or read.
- No dedicated server login, password, HMAC secret, or provider token was created.
- No real database connection was opened by this composition code.
- No routes were mounted on a running server and no public ingress was enabled.
- No provider execution handler was connected; external effects remain disabled.
- No production schema, data, RLS, Auth, or Storage was changed.
- No paid resource was created, no workflow was manually dispatched, and no
  merge to `main` was performed.

## Remaining gates

1. Review and pass CI for this runtime assembly.
2. Approve a separate, least-privilege server login and secret-management plan.
3. Verify each role-specific connection against the development project only.
4. Test JWKS rotation, real JWT verification, and TLS using synthetic accounts.
5. Wire the trusted channel proof and record-access adapters.
6. Perform a separate private-ingress and operational-readiness review.

This is an integration scaffold, not production readiness.


## Latest CI result — commit 8ef1e3fc080828bbfa6f21ed75d68c2e3ba010c7

- Jusoor AI Engine validation: success, 286 passed, 64 skipped.
- Gateway foundation migration and adapter integration: success.
- Synthetic PostgreSQL 16 migration/grant validation: success.
- Dedicated-role adapter and runtime tests: 7 passed, including the new
  composition, explicit internal-app construction, role mismatch, and JWKS
  cache-bound checks.
- V3 preview safety and browser tests: success.

One earlier run exposed a test-only incompatibility with FastAPI's deferred
included-router representation. The assertion was changed to inspect the
generated OpenAPI path set and verify that documentation endpoints are
disabled; the corrected CI run passed.

The PostgreSQL log includes an expected foreign-key violation from the
rollback test fixture. The test verifies the transaction rolls back and the
CI job completes successfully.

These are CI-only synthetic checks. They do not constitute a live Supabase
connection, real JWT/JWKS network verification, provider execution, or
production-readiness approval.


## Follow-up: guarded outbox entrypoint

The runtime exposes `process_one_authorized(handler, now=...)`, which binds
the outbox worker to the runtime's own fresh PostgreSQL authorization guard.
This convenience entrypoint does not accept a caller-supplied authorization
callback, preventing accidental omission or replacement of the guard through
the normal runtime path. The handler must still enforce provider-side
idempotency; no provider handler is installed.

Verification at commit `23117f15cfdf6abccc07adace3a438691f447eae`:

- Gateway foundation and adapter CI: success; 8 passed.
- AI Engine CI: success; 286 passed, 64 skipped.
- V3 preview safety and browser CI: success.

All tests remain synthetic/CI-only. No live project connection or external
side effect was performed.
