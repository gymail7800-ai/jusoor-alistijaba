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
| `main.py` + `gateway_bootstrap.py` | Optional gateway mounting when `JUSOOR_GATEWAY_ENABLED=true` and a trusted `JUSOOR_GATEWAY_RUNTIME_FACTORY` are supplied; disabled by default in Settings | No production runtime factory is committed or configured here; deployment-owned secret/connection injection and full integration tests are still required |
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
