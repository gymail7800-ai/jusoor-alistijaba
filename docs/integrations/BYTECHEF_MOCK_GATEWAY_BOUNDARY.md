# ByteChef mock gateway boundary

**Status:** synthetic local contract only; not a live ByteChef integration.

The ByteChef mock modules define a deterministic request/result shape for synthetic
cases. They do not authenticate callers, persist work, contact ByteChef, send
Telegram messages, invoke an LLM, or perform database writes.

## Trust boundary

`TrustedWorkflowContext` is a typed test contract, not proof of authentication.
Its boolean/literal claims can be constructed by ordinary Python code. Never
accept it from request JSON, headers, query parameters, browser state, or agent
output. `prepare_mock_dispatch` must remain a local test helper, not an HTTP
authorization endpoint.

## Existing Jusoor components (development branch)

| Component | What the code currently provides | What is still missing for live use |
|---|---|---|
| `main.py` + `gateway_bootstrap.py` | Optional gateway mounting when `JUSOOR_GATEWAY_ENABLED=true` and a trusted `JUSOOR_GATEWAY_RUNTIME_FACTORY` are supplied; disabled by default in Settings | No deployment-owned ingress runtime factory is committed or configured here. `server_runtime.py` does provide a private-service composition builder, but it does not load deployment credentials, create the trusted channel-session ingress resolver, mount the gateway execution route, or provide record/classification adapters |
| `SupabaseWebChannelAdapterMiddleware` | Verifies a Supabase JWT and derives hashed web actor/session context | The bootstrap currently composes the web adapter only; a separately reviewed Telegram/upstream adapter is not included |
| `TrustedIdentityMiddleware` + `PostgresTrustedIdentityResolver` | Re-verifies JWT, checks active membership and channel binding, and obtains/touches a durable channel session | Must be composed with real least-privilege connection factories and validated against the deployed schema |
| `PostgresChannelSessionRepository` | Persists expiring sessions, checks active binding/membership, supports revocation and audit | Dedicated DB role, grants, secrets, and production integration are not provisioned by this POC |
| `GatewayExecutionService` | Re-resolves principal, checks tenant/record scope and policy, then queues consequential actions only after approval | Record-access and data-classification adapters, approval service wiring, and a narrowly scoped dispatcher for any permitted non-consequential actions need production implementations |
| `PostgresApprovalRepository` | Concrete transactional adapter for approval request/approve/reject/consume and atomic approved-outbox enqueue; integration tests exist | The repository adapter is not yet wired into a deployment-owned runtime factory or the live Supabase project |
| `PostgresExecutionOutboxWorker` | Claims/finalizes durable jobs, checks authorization through an injected callback, and marks ambiguous outcomes unknown | No production handler or ByteChef adapter is wired; no worker is enabled |
| `bytechef_gateway_mock.py` | Prepares a synthetic, local-only envelope | It does not prove the authenticity of its context or dispatch anything |

## Safe composition sequence

1. Keep the gateway disabled until a separately reviewed runtime factory exists.
2. Compose a trusted channel adapter, JWT verifier, membership/binding resolver,
   and durable session repository using dedicated least-privilege database roles.
3. Compose record-access and data-classification resolvers with the execution
   service; reject unknown actions and tenant mismatches by default.
4. Compose `PostgresApprovalRepository` with a private HMAC digest key. Verify
   independent approver, exact intent binding, expiry, replay resistance, and
   transactional outbox creation using isolated PostgreSQL integration tests.
5. Keep the outbox worker disabled until its authorization callback and handler
   are reviewed. Any external handler must enforce idempotency at the effect
   boundary and have explicit timeouts and reconciliation for unknown outcomes.
6. Only after a separate security/privacy/cost review may a narrowly scoped
   ByteChef adapter be proposed. ByteChef must never become the authorization
   authority or receive direct Supabase credentials.


## Runtime composition audit (2026-12-12)

The repository already has a useful isolated composition test in
`services/ai-engine/tests/test_gateway_bootstrap.py`. It verifies that the
web JWT adapter, trusted identity resolver, and internal execution route are
mounted together; that a missing bearer token is rejected before identity or
execution services are called; and that supplying a runtime does not override
the default-disabled gateway setting. Its verifier, resolver, and execution
service are test doubles, so this is a wiring test, not proof of database or
deployment readiness.

A production factory cannot safely be assembled by simply passing
`PostgresApprovalRepository` into `GatewayExecutionService`. The service
expects a `HumanApprovalAuthority` with a principal-oriented
`enqueue_approved_execution(..., organization_ref, message_text)` contract,
while the Postgres repository accepts an `ApprovalActor`, a precomputed
intent digest, and a timestamp. The intended bridge is
`HumanApprovalService` plus a private digest implementation and a trusted
principal-to-approval-actor conversion; those pieces must be composed and
tested together.

The remaining concrete runtime dependencies are:

- A principal resolver that re-reads the active organization membership and
  role for each authorized channel session.
- A record-access verifier and data-classification resolver backed by trusted
  server-side records, not caller-supplied fields.
- A dispatcher with a strict action allowlist. Consequential actions must
  remain in the approval/outbox path and must never dispatch inline.
- A worker authorization callback that rechecks current membership, binding,
  approval and action scope, plus an effect handler with idempotency at the
  destination. Neither is currently enabled.
- Deployment-owned PostgreSQL connection factories using the dedicated
  least-privilege roles, and private HMAC/JWKS configuration supplied at runtime.
- A separately authenticated Telegram adapter before Telegram can use this
  gateway. The current bootstrap's web adapter cannot be reused as proof of
  Telegram sender authenticity.

Until these dependencies exist and pass isolated PostgreSQL integration tests,
the safe next step is test-only composition work. Do not add a production
factory with placeholder implementations, permissive dispatchers, or guessed
credentials.


## Existing isolated PostgreSQL coverage

The repository already has separate PostgreSQL integration suites; they should be
reused rather than replaced with a new production-like test harness:

- `services/ai-engine/tests/integration/test_postgres_channel_sessions.py`
  exercises active binding/membership checks, idle and absolute expiry, revocation,
  and owner/admin revocation using the dedicated session role.
- `services/ai-engine/tests/integration/test_postgres_approval_repository.py`
  exercises pending/approved/rejected/expired states, independent approvers,
  intent binding, one-time consumption, and privilege boundaries.
- `services/ai-engine/tests/integration/test_gateway_foundation_adapters.py`
  composes identity lifecycle, identity reads, approvals, outbox enqueue,
  authorization guard, worker, and status reader against the tracked migration
  using synthetic identities and separate database roles.
- `services/ai-engine/tests/test_gateway_execution.py` and
  `services/ai-engine/tests/test_gateway_bootstrap.py` cover the execution
  policy and HTTP composition with test doubles.

**Important coverage gap:** the PostgreSQL foundation integration test invokes
the approval repository and outbox worker directly. It does not construct one
end-to-end `GatewayExecutionService` using a real principal resolver,
record-access verifier, classification resolver, `HumanApprovalService`,
and dispatcher. The HTTP bootstrap test uses test doubles rather than the
PostgreSQL adapters. Therefore, current coverage proves important components
and role boundaries independently, but not the complete live runtime
composition.

The existing approval PostgreSQL workflow runs only on its configured path
filters and its own isolated PostgreSQL service. Do not treat a green AI-engine
unit workflow as a substitute for that integration suite, or vice versa.

## Readiness decision

**Not ready for live integration.** The repository contains more implementation
than a set of interfaces alone: a Postgres approval adapter, session repository,
worker primitives, and an optional FastAPI composition root are present. But
there is no committed production runtime factory, no deployed trusted adapter
for Telegram, no configured least-privilege runtime credentials/roles, and no
ByteChef adapter or enabled worker. CI success validates the tested code paths;
it does not prove live Supabase/Render readiness.

No production data, credentials, infrastructure, paid services, external
dispatch, merge, or deployment are part of this mock POC.

## Fresh authorization at worker time (2026-12-12)

The PostgreSQL approval integration suite now also exercises the worker authorization
guard after queueing. It changes the requester's membership to suspended, changes the
approver's role to an ineligible role, and suspends the approver; in each case the
worker records an authorization denial and does not invoke its handler. These tests
run against the ephemeral PostgreSQL workflow and use synthetic identities only.

**Remaining channel-binding limitation:** the current outbox row and ExecutionJob
carry organization, requester, action, record, approval, and intent digest, but do
not carry the originating channel_binding_id or channel_session_id. The worker
authorization guard therefore rechecks current requester/approver membership and
approval scope, but cannot yet recheck whether the exact originating channel binding
or session was revoked after enqueue. The session repository separately enforces
binding/session revocation when a new inbound event is authorized; that does not
retroactively prove the queued job's original binding remains active.

The originating channel context is now carried through the development-only
approval/outbox path:

- `GatewayExecutionService` passes the verified `AuthorizedChannelSession` to
  `HumanApprovalService`; caller-supplied IDs are not accepted as arguments.
- The approval repository locks and rechecks the referenced binding and session
  in the same transaction before consuming approval and inserting the outbox row.
  It verifies binding/session IDs, organization, user, platform, bot reference,
  active status, and both expiry timestamps.
- The outbox stores both references; `ExecutionJob` carries them through claim
  and unknown-outcome reconciliation.
- The worker authorization guard rejects missing references and rechecks the exact
  binding/session rows, their organization/user scope, binding relationship,
  active status, and session expiry immediately before the handler.
- PostgreSQL integration coverage includes revoked binding, revoked session,
  expired session, cross-tenant binding substitution, and legacy NULL references.
  Each denial must record `authorization_denied` without calling the handler.

The schema remains a draft and is applied only to the ephemeral PostgreSQL CI
service. The CI workflow loads that draft after the identity, channel-session,
approval, and base outbox schemas. No live Supabase migration, production runtime
wiring, worker enablement, ByteChef connection, or external dispatch is included.
The checks must pass on the new commit before this boundary can be considered
verified.


## Clarified runtime boundary

The repository contains two distinct composition layers that must not be conflated:

- `build_jusoor_server_runtime(...)` composes private identity lifecycle, approval, status, and worker services from injected role-bound connection factories. It does not read environment variables, load secrets, open connections during composition, start a listener, or mount the channel-ingress execution endpoint.
- `gateway_bootstrap.py` can mount the authenticated web ingress only when the host supplies a complete `GatewayRuntimeDependencies` bundle. No deployment-owned factory currently builds that bundle from private credentials and the live service adapters.

The PostgreSQL end-to-end test added on this branch now composes the real channel-session resolver, approval repository, outbox, and worker against ephemeral PostgreSQL. JWT verification, record-access, data-classification, and the final handler remain synthetic test doubles. This closes a CI composition gap; it does not certify deployment credentials or a live integration.
