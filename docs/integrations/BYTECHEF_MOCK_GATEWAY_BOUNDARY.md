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
