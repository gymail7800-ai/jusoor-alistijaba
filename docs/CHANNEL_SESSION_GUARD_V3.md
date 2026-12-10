# Durable Channel Session Guard — Jusoor V3

## Status

A server-side channel-session guard, PostgreSQL draft, queue-worker gate, and
session revocation API contract have been added to `jusoor-v3-development`.
All API routers remain unmounted. No live LangBot, Supabase, or CrewAI runtime
is connected.

## Session model

- First inbound event from a verified active channel binding creates a durable
  session record.
- Each subsequent event checks the channel binding and organization membership
  again before the session can be touched.
- Sessions have both a fixed absolute lifetime (default 24 hours) and a sliding
  idle lifetime (default 30 minutes, capped by absolute expiry).
- Expired or revoked sessions are terminal; a later message cannot reactivate
  them.
- If the binding is revoked or membership is suspended/revoked, the next event
  denies access and marks the existing session revoked.
- Explicit session revocation is owner-only or system-admin-only within the
  organization and inserts a metadata-only audit event in the same transaction.

## Privacy

- Raw upstream session IDs are HMACed at trusted ingress before queue insertion.
- The durable inbox stores only `session_id_hash`, never the raw upstream
  session ID.
- Actor IDs remain HMACed separately.
- Session HMAC keys are injected independently; no secret loading or rotation
  mechanism is included in this slice.

## Agent execution boundary

`LangBotQueueWorker.process_one_authorized` is the agent-facing entry point.
It fails closed if no session guard is configured, rejects group chats, revalidates
the session before invoking the handler, and passes the authorized session to
the handler. Only private/person sessions can reach an agent-facing handler.
A missing, expired, revoked, or invalid session schedules a generic
`authorization_denied` retry and does not call the handler.

The older `process_one` method is for non-business plumbing only. It must not
be used to invoke CrewAI, external tools, beneficiary workflows, or any
consequential action. Even after session authorization, handlers must enforce
role/action authorization and explicit human approval before consequential
operations. No CrewAI dispatch has been added.

## Database boundary

- Tracked migration: `supabase/migrations/20261210000400_channel_sessions.sql` (applied to the isolated `jusoor-dev` project). The earlier draft remains as design history.
- Dedicated `jusoor_channel_session` role is NOLOGIN and BYPASSRLS.
- It can SELECT membership/binding rows and session rows, INSERT/UPDATE session
  rows, and INSERT metadata-only audit events.
- PostgreSQL requires UPDATE privilege for `SELECT ... FOR UPDATE`; the role
  receives only column-level `UPDATE(id)` on membership and binding tables to
  permit row locking. It has no UPDATE privilege on status, role, organization,
  actor hash, or other mutable columns.
- The connection factory must SET ROLE to this dedicated role and must never
  be exposed to browser, anon, authenticated, service-role, or agent code.

## Verification

- Unit tests cover HMAC pseudonymization and fail-closed worker gating.
- Ephemeral PostgreSQL tests cover session creation/touch, idle and absolute
  expiry, membership suspension, binding revocation, owner/admin revocation,
  cross-member denial, and audit insertion.
- LangBot ingress tests cover session-ID hashing before queue admission.
- No test uses real beneficiary data or a live database.

## Remaining gates

- API and ingress routers remain unmounted.
- Session HMAC key versioning and rotation/re-hash migration are not implemented.
- Session cleanup/retention jobs are not implemented; expired sessions are
  rejected on access but require a reviewed cleanup policy.
- Queue payload text remains sensitive and needs encryption-at-rest, retention,
  and restricted operational access before production.
- The queue worker has not been connected to CrewAI or any business action.
- Dedicated connection provisioning, secret manager integration, rate limits,
  monitoring, and deployment review remain outstanding.

## Non-actions

Only the isolated `jusoor-dev` schema received the channel-session migration. No Supabase Auth settings, secrets, production data, LangBot deployment, CrewAI runtime, production branch, merge, or Render deployment was changed. All PostgreSQL tests run against ephemeral synthetic CI
databases.
