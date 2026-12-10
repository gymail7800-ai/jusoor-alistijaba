# LangBot Channel Session Design — Jusoor V3

## Status

Design proposal only. No channel-session credential is issued, no account-linking
route exists, no database schema is applied, and no bot or CrewAI runtime is
connected. This document is a security design gate for a future isolated
implementation.

## Decision

Use a **server-side channel session record**, not a self-contained bearer token
inside chat messages. The authenticated account-linking ceremony creates the
binding. Subsequent signed LangBot events are mapped to that binding by the
trusted tuple `platform + bot_ref + actor_ref_hash`. The Gateway then resolves
the subject and organization from server-side records and re-checks active
membership and authorization on every task.

This avoids putting a reusable credential in chat history, message bodies,
URLs, or client-controlled metadata. It also avoids treating a bot HMAC
signature as proof of the user's Jusoor account.

## Account-linking ceremony

1. The user signs in through the real Supabase Auth flow in a trusted Jusoor
   interface. LocalStorage demo authentication is not accepted.
2. The user chooses an organization from memberships returned by the
   server-side identity service. The client cannot submit a role or arbitrary
   subject identifier.
3. The server verifies the Supabase JWT, active membership, and permission to
   link a channel for that account and organization.
4. The server creates a cryptographically random, single-use linking challenge.
   Only a keyed hash of the challenge is persisted. It is bound to the
   subject, organization, platform, bot, intended operation, and a short
   expiry (recommended 5 minutes).
5. The user sends the challenge to the configured bot in a private chat.
   The bot webhook must pass the existing HMAC signature, timestamp, bot
   allowlist, body-size, and parsing checks.
6. The trusted ingress derives the actor digest from the authenticated webhook
   context. A server-side transaction verifies the challenge hash, expiry,
   unused state, platform/bot scope, and private-chat requirement; it then
   consumes the challenge and creates the pending/active channel binding and
   session record atomically.
7. The server reports success only to the authenticated Jusoor interface.
   The bot reply must not reveal account, organization, role, or personal data.

Challenges must be rate-limited by account, IP/device signal where available,
bot, and actor digest. Failed attempts must not disclose whether a code belongs
to another account. Group chats are not eligible for account linking.

## Session record and resolution

A future server-side record should include:
- opaque session reference (never a client-selected ID);
- subject and organization references;
- platform, bot reference, and actor HMAC digest;
- status (active, revoked, expired);
- created/last-used/expiry timestamps;
- key/version metadata for actor digest rotation;
- metadata-only audit references.

The session must have a short absolute lifetime (recommended 7 days maximum)
and an idle timeout (recommended 24 hours), both configurable and tested.
Revocation must take effect on the next event. Membership suspension/revocation
must deny access immediately even if the channel session remains active.

For every inbound event, the Gateway must:
1. accept trusted platform/bot/actor context only from the verified LangBot
   adapter, never from message text or user-supplied fields;
2. find exactly one active channel binding/session for the tuple;
3. verify session expiry, idle timeout, revocation, and organization scope;
4. re-read current membership status and role from the server-side repository;
5. evaluate the capability policy for the requested operation;
6. fail closed on missing, duplicate, ambiguous, or unavailable records.

A session does not freeze a role. Role changes and membership revocations take
effect through current membership lookup.

## Security requirements

- Challenge entropy: at least 128 bits from a cryptographically secure RNG.
- Persist only a keyed hash of the challenge; never log or persist plaintext.
- Constant-time hash comparison and atomic single-use consumption.
- Challenge TTL no longer than 5 minutes; strict attempt limits and cooldown.
- Bind challenge to platform, bot, organization, subject, and private actor.
- Prevent challenge replay and concurrent double-consumption using a database
  transaction and row lock/conditional update.
- Session revocation and challenge consumption must be audited atomically.
- Actor HMAC keys require key IDs, rotation and re-binding strategy; do not
  silently change the digest key.
- Do not use a JWT or opaque token from chat as an authentication credential.
- Do not accept role, organization, subject, or authorization scope from the
  inbound message.
- Do not place message text, raw actor IDs, challenge values, session secrets,
  or bearer tokens in logs or audit metadata.
- Encrypt retained message payloads at rest, enforce retention/deletion, and
  restrict operator access.
- Rate-limit ingress and account-link attempts; add abuse monitoring without
  storing message content in telemetry.

## CrewAI dispatch gate

Channel session resolution is necessary but not sufficient for agent execution.
Before any CrewAI dispatch, the Gateway must construct a minimal allow-listed
task envelope containing only verified subject/organization references,
server-derived role/capabilities, a correlation ID, and approved task input.
Agents must not receive database credentials, service-role tokens, arbitrary
SQL, unrestricted network access, or raw beneficiary data by default.

Agents may initially produce advisory drafts only. Any consequential action
requires an explicit human approval record bound to the exact action,
parameters, organization, approver, expiry, and idempotency key. Approval
cannot be inferred from a chat message such as "yes" without a separately
authenticated confirmation flow.

## Isolated verification plan

Before any live integration:
- unit tests for challenge entropy, hash-only persistence, expiry, attempt
  limits, scope mismatch, replay, concurrent consumption, and generic errors;
- PostgreSQL integration tests for atomic consume + binding/session creation,
  uniqueness, revocation, expiry, and least-privilege role grants;
- tests proving suspended/revoked memberships deny immediately;
- tests proving group chats, unsigned webhooks, stale signatures, and
  client-supplied identity fields cannot link or authorize;
- end-to-end tests using synthetic identities and a disposable database;
- security review of retention, rate limiting, key rotation, observability,
  and human approval before mounting routes or connecting CrewAI.

## Explicit non-actions

This proposal does not authorize or perform changes to the current Supabase
project, Auth settings, secrets, GitHub Actions secrets, production branches,
deployments, real beneficiary data, or external messaging accounts. No SQL in
this document is a migration.
