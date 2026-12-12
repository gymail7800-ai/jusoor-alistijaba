# ByteChef mock gateway boundary

**Status:** local contract test only; not a live security boundary.

This companion to the synthetic ByteChef POC models the information a future
Jusoor server-side gateway would need before preparing a workflow envelope:
verified actor identity, active organization membership, a narrowly allowed
reviewer role, a request ID, a timezone-aware expiry, and a verified human
approval reference.

## Important trust limitation

TrustedWorkflowContext is a typed data contract, not proof of authentication.
The module does not verify JWTs, query memberships, validate approval records,
or establish tenant isolation. Only trusted host middleware and a durable
Jusoor approval service may construct this context in a future integration.
Client-supplied claims must never be passed through as trusted context.

## Mock behavior

prepare_mock_dispatch rejects expired contexts and produces a local envelope
with external_dispatch=false, database_writes=false, and
requires_human_review=true. It does not call ByteChef, Supabase, Render,
Telegram, an LLM, or any external endpoint. Synthetic SYN-... case references
remain mandatory through the existing request model.

## Required future gates (not implemented here)

1. Verify Supabase JWT signature, issuer, audience, expiry, and subject server-side.
2. Resolve exactly one active organization membership and role from the database.
3. Verify a durable, scoped, unexpired approval record in Jusoor.
4. Enforce operation allowlists, tenant scope, replay/idempotency, timeouts, and audit events.
5. Keep ByteChef credentials and network access server-side; never grant it direct Supabase authority.
6. Conduct security/privacy review and obtain separate approval before any runtime, deployment, or external dispatch.

No production data, credentials, infrastructure, or paid services are used.


## Relationship to existing Jusoor security components

The mock envelope must not become a second identity or approval system. The
development branch already contains these separate server-side components:

| Existing component | Intended responsibility | Current limitation |
|---|---|---|
| GatewayIdentityRuntime / gateway_identity_api.py | Verify Supabase JWT and resolve actor through trusted channel context, active membership, and channel binding | Router is intentionally unmounted; trusted channel middleware and production secret/connection injection are not composed |
| PostgresChannelSessionRepository | Recheck active binding/membership and maintain expiring durable channel sessions | Requires a provisioned least-privilege DB role and a trusted host integration |
| GatewayExecutionService | Re-resolve principal, check organization/record scope, apply capability policy, and require human approval for consequential actions | Injected ports need production implementations and security tests; API router is unmounted |
| HumanApprovalAuthority port | Atomically bind and consume a one-time approval to actor, organization, action, and record | A production implementation and end-to-end transaction/replay tests remain prerequisites |
| bytechef_gateway_mock.py | Exercise a synthetic local envelope after a caller supplies typed evidence | Does not establish the authenticity of that evidence and must never be exposed as an authorization endpoint |

### Safe future composition

1. The host app authenticates the inbound request and constructs trusted channel context.
2. The identity runtime resolves the Supabase subject, channel binding, and active membership.
3. The session repository authorizes/touches the durable channel session.
4. The execution service independently re-resolves the principal and enforces role, tenant, record, and approval policy.
5. Only a narrowly scoped, approved outbox item may later be handed to a ByteChef adapter after separate review and explicit activation approval.

The mock helper is a test fixture for contract shape only. Production code must
not accept TrustedWorkflowContext from request JSON, headers, query parameters,
agent output, or a browser. Do not mount this mock helper as an HTTP route and
do not treat its boolean/literal fields as cryptographic or database evidence.

## Readiness decision

**Not ready for live integration.** The identity/session/approval components are
not yet composed into a deployed host application with production-grade secret
injection, least-privilege database roles, durable approval consumption, and
end-to-end tenant/replay tests. The next engineering gate is a read-only
composition review and test plan—not a ByteChef connection or deployment.
