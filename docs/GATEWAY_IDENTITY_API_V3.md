# Jusoor Gateway Internal Identity API — V3

## Status

Development-branch source only. The router is not mounted in a running service,
no server has been deployed, and no live Supabase project or database was changed.

## Route contract

- `POST /internal/identity/resolve`
- Requires `Authorization: Bearer <Supabase access token>`.
- Requires `request.state.trusted_channel_context` to contain a validated
  `TrustedChannelContext` instance set by server-side authenticated middleware.
- Does not accept a request body, query parameter, or client header as a source
  of platform, bot reference, actor reference, organization, role, or subject.
- Calls the injected `GatewayIdentityRuntime`, which verifies the JWT, hashes
  the raw actor reference, and checks active channel binding and organization
  membership through the read-only repository.
- Returns only subject reference, organization reference, role, and fixed
  verification flags. It never returns the bearer token, raw actor reference,
  actor HMAC, or secrets.
- Invalid bearer token returns generic 401. Missing/untrusted adapter context
  or unresolved authorization returns generic 403.

## Critical trust boundary

The router does **not** authenticate Telegram, LangBot, or any other channel
adapter. It only consumes context that a separate trusted server-side adapter
has already authenticated and attached to the ASGI request. A browser/client
must never be allowed to set this request state.

The existing `verify_langbot_signature` helper is a pure HMAC verifier; it is
not a deployed middleware, does not establish durable replay protection, and
does not by itself authenticate a real inbound LangBot service. A production
adapter must verify the raw request body and timestamp/signature before parsing,
use a distributed replay/idempotency store, bind bot configuration to a
server-side allowlist, and attach the trusted context only after successful
verification.

## Explicit limitations

- The endpoint requires both a valid Supabase JWT and a matching channel binding.
  It is not a Telegram-only login flow; ordinary bot updates do not inherently
  carry a Supabase user JWT.
- No channel signature middleware, Telegram webhook verification, LangBot
  network route, API key, secret manager, connection pool, production rate
  limiter, audit writer, or app startup lifecycle is included.
- No CORS policy, deployment ingress policy, TLS termination, or network
  isolation is configured here. The host deployment must keep this internal
  route private and enforce request-size limits and distributed rate limiting.
- The route is not a substitute for authorization on each business operation.
  Every protected action must re-check role, resource scope, record access,
  and human approval on the server.
- No access tokens or request bodies are logged by this module.

## Verification

The tests use FastAPI TestClient and an in-memory runtime stub. They verify
fail-closed behavior, server-state-only channel context, bearer parsing,
generic denial responses, and minimal response fields. They do not verify a
real adapter, JWT signature, database, Supabase Auth, or deployment.
