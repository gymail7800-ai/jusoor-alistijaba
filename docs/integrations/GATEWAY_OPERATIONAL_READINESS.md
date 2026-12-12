# Jusoor Gateway Operational Readiness Gate

**Status: NOT READY FOR LIVE EXECUTION**  
**Scope:** development branch and isolated CI only. This document is an implementation contract, not permission to enable the gateway or apply a database migration.

## 1. What exists

- `gateway_bootstrap.py` provides an optional FastAPI ingress composition point. It remains disabled unless the host explicitly enables it and supplies a trusted runtime factory.
- `SupabaseWebChannelAdapterMiddleware` verifies the Supabase JWT and derives web actor/session hashes.
- `PostgresTrustedIdentityResolver` checks the channel binding and active organization membership, then creates/touches a durable channel session.
- `PostgresChannelSessionRepository` persists expiry and revocation state using the dedicated `jusoor_channel_session` database role.
- `HumanApprovalService` and `PostgresApprovalRepository` bind an independent approval to the exact intent and atomically enqueue the outbox item.
- `PostgresExecutionAuthorizationGuard` rechecks approval, memberships, binding, session scope, revocation and expiry before a worker may call its handler.
- `PostgresExecutionOutboxWorker` handles leases, idempotency metadata, definitive results and unknown outcomes.

`build_jusoor_server_runtime(...)` is a private-service composition builder for the identity lifecycle, approvals, status reader and worker. It is not a deployment factory for the authenticated gateway ingress: it does not load secrets, create database connections, mount the gateway route, or provide the trusted channel-session resolver.

## 2. Remaining deployment blockers

| Area | Required before any live enablement |
|---|---|
| Runtime composition | A reviewed deployment-owned factory must create the complete `GatewayRuntimeDependencies` bundle and connect the verified web adapter, channel-session resolver, execution service, approvals, record-access and classification adapters. |
| Database capabilities | Distinct backend connection factories must return the exact effective role expected by each adapter. Include the separate `jusoor_channel_session` capability for inbound web session authorization. |
| Credentials | Database login credentials, actor HMAC key, upstream-session HMAC key, approval-digest HMAC key, and Supabase JWKS configuration must be supplied from a private secret manager. HMAC keys must meet the constructors' minimum 32-byte requirement. |
| Least privilege | Each login must be limited to its one reviewed NOLOGIN capability role. Never grant these BYPASSRLS roles to `anon`, `authenticated`, `service_role`, browsers, or AI agents. Do not share a broad database login across unrelated capabilities. |
| Data authorization | Record-access and data-classification adapters must query trusted server-side metadata. Caller-supplied record ownership, classification, role, or organization is never authoritative. |
| Worker | The worker must remain disabled until the fresh authorization guard, action allowlist, handler idempotency, timeouts, and unknown-outcome reconciliation are reviewed together. |
| Channel coverage | The current ingress adapter is web-only. Telegram requires a separate upstream signature/authentication adapter and independent tests before it can be connected. |
| Operations | Private ingress/network controls, monitoring, audit retention, incident response, backup/restore, and rollback procedures must be reviewed. |

## 3. Secret and environment-variable handling

The current application configuration recognizes `JUSOOR_GATEWAY_ENABLED` and `JUSOOR_GATEWAY_RUNTIME_FACTORY`. The runtime factory itself must be trusted deployment code; its module path is not a secret.

There is not yet a committed, reviewed environment-variable contract for the database connection factories, HMAC keys, JWKS fetcher, record-access resolver, or dispatcher. Do not invent variable names, place secrets in source control, or enable the gateway while these interfaces remain undefined. A future implementation must validate presence and format without logging values.

Never use a Supabase publishable/anon key as a server database credential. Never expose a Supabase service-role or secret key in browser code, public HTML, GitHub, logs, or chat.

## 4. Database and RLS rules

- The SQL in `supabase/drafts/` is draft-only and must run only in disposable PostgreSQL CI until separately reviewed.
- The execution outbox must carry both `channel_binding_id` and `channel_session_id`; NULL or mismatched references are denied by the worker.
- Existing queued rows without trustworthy channel references must not be backfilled by guessing their originating session.
- Server-only tables intentionally have no browser access. RLS enabled with no public policy is a safe closed state for these private tables; do not add permissive policies to silence an informational linter warning.
- `NOLOGIN BYPASSRLS` roles are privileged capabilities, not ordinary app users. They must only be assumed by narrowly scoped server-side login identities after explicit review.
- Any future migration must be additive, versioned, tested against the complete draft chain in ephemeral PostgreSQL, and include a rollback/reconciliation plan.

## 5. Required verification sequence

1. Run the complete PostgreSQL workflow, including the end-to-end web-ingress → membership/binding → durable session → human approval → outbox → worker test.
2. Verify every role's effective identity and column/table grants, including denied operations.
3. Verify anonymous, ordinary authenticated, each business role, and administrator denial/allow cases using synthetic identities only.
4. Test revoked binding, revoked session, expired session, cross-tenant substitution, duplicate request/replay, expired approval, and worker authorization failure.
5. Review the deployment factory and secret-manager wiring without printing secret values.
6. Run a no-side-effect preview with the gateway and worker still disabled.
7. Obtain a separate explicit approval before any live schema migration, secret creation/rotation, gateway enablement, Telegram/ByteChef connection, external dispatch, or production deployment.

## 6. Rollback

The safe default is `JUSOOR_GATEWAY_ENABLED=false`, `AI_ENGINE_ENABLED=false`, and `AI_ENGINE_MODE=mock`. If any preflight or integration check fails, keep these settings unchanged, do not start the worker, and revert only the development-branch code change. Do not attempt to repair a failed deployment by widening database grants or RLS policies.

## 7. Current decision

CI composition coverage can be improved independently of deployment readiness. A green CI run proves only the isolated code paths exercised by that run. It does not prove live Supabase schema parity, Render secret availability, private network controls, or safe external side effects.

**No live migration, credential operation, worker start, external dispatch, merge, or deployment is authorized by this document.**
