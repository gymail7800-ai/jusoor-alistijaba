# Authenticated Channel-Link API — Jusoor V3

## Status

A server-side FastAPI router factory and tests are now present. The router is
intentionally **not mounted** in the application. It has no secret loading,
database connection setup, network listener, or production deployment.

## Endpoint contract

`POST /internal/channel-links`

Required:
- Authorization: Bearer token verified by the injected Supabase JWT verifier.
- JSON: `platform`, allowlisted `bot_ref`, and the user's selected
  `organization_ref`.

The API derives the subject from verified JWT claims, reads memberships from
the injected server-side repository, and requires exactly one active membership
for the selected organization. The role and subject are never accepted from
the request body. Unknown bots, invalid tokens, inactive/missing/duplicate
memberships, and dependency failures fail closed.

Successful responses return a single-use challenge once, with a 300-second
lifetime. The challenge is not logged or persisted in plaintext by the service.
The caller must show it only to the authenticated user. The user sends it to
the selected bot in a private chat.

## Important implementation correction

The previous challenge service required a `VerifiedIdentity` that already
contained an active channel binding. That made the initial linking ceremony
impossible for a user who had not yet linked a channel. The service now accepts
a distinct `VerifiedLinkAccount` created only after JWT verification and an
active server-side membership check. It does not claim that a channel is
already bound.

## Required before mounting

- Add per-account, per-IP/device, per-bot and per-actor rate limiting.
- Add CSRF/origin protection if the route is called by a browser session.
- Use secret-manager-backed JWT/JWKS, HMAC actor key and challenge pepper.
- Provide dedicated least-privilege DB connection configuration.
- Ensure selected organization is constrained by the authenticated membership
  query (implemented) and that the repository enforces current membership.
- Wire a trusted webhook adapter that supplies private-chat status and actor
  context only after signature verification.
- Add session idle/absolute expiry, revocation and HMAC key rotation.
- Perform security review and end-to-end tests with a disposable environment.

## Explicit non-actions

No route is mounted; no current Supabase Auth, database, secrets, bot, or
beneficiary data was accessed or changed. No production deployment, branch
merge, or CrewAI execution was performed.
