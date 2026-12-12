# Channel Linking Implementation — Jusoor V3

## Status

First implementation slice: challenge service and PostgreSQL adapter source.
No HTTP routes are mounted, no real Supabase Auth request is handled, and no
live database, bot, secret manager, or CrewAI service is connected.

## Implemented

- 192-bit CSPRNG one-time challenge, returned once to the authenticated caller.
- Five-minute expiry and HMAC-SHA256 challenge digest using an injected
  server-only pepper; plaintext challenge is not persisted.
- Target platform and bot are bound into the stored challenge.
- Completion accepts only trusted adapter context and rejects group chats.
- Actor identifier is HMAC-pseudonymized before persistence.
- PostgreSQL adapter locks the challenge row, consumes it once, creates the
  active channel binding, and writes metadata-only audit in one transaction.
- Challenge consumption and binding/audit creation roll back together if any
  database operation fails.

## Required runtime wiring

The caller of `ChannelLinkService.issue` must be an authenticated server route
using a cryptographically verified Supabase JWT and current active membership.
The caller of `complete_from_trusted_webhook` must be the authenticated
LangBot ingress adapter, not a public route accepting arbitrary JSON fields.
The connection factory must use a dedicated server-side login and
`SET ROLE jusoor_identity_writer`; the pepper and actor HMAC key must come from
a secret manager. Neither key may be placed in browser code or GitHub source.

## Remaining hardening before mounting

- Add persistent per-challenge attempt accounting and account/bot/actor rate
  limits at the ingress and route layers.
- Add challenge cleanup/retention and alerting for repeated failures.
- Add key identifiers and rotation/rebinding support for actor HMAC digests.
- Add PostgreSQL integration tests against the actual new draft and test
  concurrency, replay, expiry, wrong bot/platform, group denial, and rollback.
- Add session expiry/idle timeout and revocation semantics; this first slice
  creates an active binding, while current resolver checks active membership
  and binding each time.
- Add real Supabase Auth account-link route and trusted LangBot adapter wiring.
- Add explicit human approval workflow before consequential CrewAI actions.

## Non-actions

The SQL is a draft only. It has not been applied to the current Supabase
project. No credentials, secrets, beneficiary records, or production data were
read or changed. No deployment, merge, or CrewAI dispatch was performed.
