# LangBot to CrewAI Dispatch Gate — Jusoor V3

## Status

Architecture contract only. The queue worker does not invoke CrewAI, tools,
business workflows, or beneficiary operations. No CrewAI process is started,
no live channel is connected, and no live database or deployment is changed.

## Trust boundaries

1. LangBot ingress authenticates the bot-to-server request using the configured
   per-bot HMAC secret and exact signed request bytes.
2. The ingress stores only a platform/bot-scoped HMAC actor digest, the
   session reference, and message text. The raw channel actor identifier is
   not persisted.
3. The PostgreSQL worker claims one durable event with a bounded lease. Its
   database role can read only the event envelope and update lifecycle fields.
4. The worker passes the event to an injected handler. That handler is not
   automatically an authenticated user or an authorized agent.
5. A separate trusted identity/session adapter and Gateway policy decision
   must be completed before any future agent dispatch.

## Current integration blocker

The existing Gateway identity resolver requires a cryptographically verified
Supabase JWT, an active server-side channel binding, and exactly one active
organization membership. A LangBot webhook event contains a signed bot
request, but it does not contain a Supabase bearer token. The bot's HMAC
signature proves the event came through the configured bot integration; it
does not prove which Jusoor account owns the channel actor, nor does it grant
an organization role.

Therefore the worker must NOT synthesize a VerifiedIdentity from the
LangBot event, trust a role or organization embedded in message text, or
bypass the Supabase JWT requirement. An active channel binding by itself is
not currently accepted as a substitute for the existing JWT verifier.

## Required design before CrewAI dispatch

A separately reviewed channel-session credential or equivalent server-side
session mechanism is required. It must be issued only after a user completes
an authenticated account-linking ceremony, be bound to platform + bot +
actor digest + subject + organization, have a narrow audience and scope,
short expiry, revocation support, key rotation, and replay protections. The
credential must never be accepted from a message body or ordinary user
metadata. The identity resolver and security tests must explicitly define
whether this mechanism supplements or replaces per-message Supabase JWT
verification.

After trusted identity resolution, the Gateway must:
- confirm active membership and exact organization scope;
- evaluate the role capability matrix server-side;
- deny by default on ambiguity, lookup failure, expired/revoked session,
  missing channel binding, or missing membership;
- restrict agent input to synthetic/deidentified material unless a separately
  approved data-access design exists;
- keep AI agents limited to advisory drafts, not consequential operations;
- require explicit human approval for verification, publication, funding,
  procurement, delivery, membership, or system-setting actions;
- pass only an allow-listed task envelope to CrewAI, never database credentials,
  service-role tokens, arbitrary SQL, or unrestricted tool access;
- record metadata-only audit events without message payloads or personal data.

## Release gate

Do not mount a production worker, create a worker database login, deploy a
channel webhook, or enable CrewAI dispatch until the channel-session design,
identity integration, authorization tests, approval workflow, encrypted
payload retention, rate limiting, observability, and isolated end-to-end tests
have been reviewed. Current CI proves the queue adapter and its PostgreSQL
privileges only; it does not prove channel identity or CrewAI authorization.
