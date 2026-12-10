# LangBot HTTP Bot Mock Adapter Harness — Jusoor V3

Status: isolated design and validation artifact; not a live integration.

## Verified upstream contract

Checked against LangBot master source:
- Inbound POST /bots/{bot_uuid} with session_id and a LangBot message array.
- Optional session_type and sender metadata.
- HMAC-SHA256 over the exact bytes of "{timestamp}." + raw_body.
- Headers X-LB-Timestamp and X-LB-Signature; timestamps outside ±300 seconds are rejected.
- Optional X-LB-Idempotency-Key for duplicate suppression.
- Outbound replies are posted to a callback URL fixed in adapter configuration, not supplied per message.
- Callback messages carry session_id, reply_to, sequence, is_final, stream, and message.

Upstream references:
- src/langbot/pkg/platform/sources/http_bot.py
- src/langbot/pkg/platform/sources/http_bot.yaml
- dev-docs/platforms/http-bot.md

## Implemented in this mock harness

- Strict Pydantic inbound envelope and bounded session/actor references.
- Plain-text segments only. Images, files, voice, mentions, and quotes are rejected pending a separate attachment policy.
- Pure HMAC verifier matching the documented signing string and ±300-second timestamp window.
- Translation into SyntheticChannelEvent with channel=http_bot, then mock engine only.
- Callback-shaped draft marked simulation_only=true and delivery_performed=false.

## Explicit non-capabilities

No HTTP server, LangBot connection, webhook registration, callback sending,
idempotency persistence, Supabase access, real identity binding, or business writes.
The signature verifier is a pure function with no secret-store integration.
No production secret belongs in tests or fixtures.

The callback-shaped object is a draft only, not proof of callback delivery.
A live adapter still needs approved isolated infrastructure, secret provisioning,
persistent replay protection, rate limiting, outbound signature verification,
identity mapping, and a separate security review.

## Local validation

From services/ai-engine:
python -m pip install -e ".[test]"
pytest -q

CI is the authoritative execution record; no local run is claimed here.


## Replay and multi-part callback simulation

- `InMemoryIdempotencyWindow` models duplicate-key admission with a bounded
  TTL cache for deterministic tests. It is process-local and volatile; it is
  not a distributed or durable replay defense.
- Callback drafts now carry a 1-based sequence, `is_final`, `stream`, and
  timestamp. Tests model a three-part turn and verify only the final part
  closes the turn.
- Streamed callback parts are cumulative snapshots according to LangBot's
  guide; a real receiver must replace the previous snapshot for the same
  streamed reply rather than append it.
- Outbound callback signatures use the same HMAC-SHA256 format but must be
  verified with the separately configured outbound secret (or the inbound
  secret only when LangBot is configured to reuse it).

## Remaining live-integration requirements

A real deployment must use durable/shared idempotency across instances,
strict callback schema and timestamp validation, bounded queues and retries,
per-session ordered delivery, rate limits, a fixed allowlisted callback URL,
secret rotation, real authenticated organization/user mapping, and human
approval for business actions. None of these live transports are enabled here.

## Session lifecycle: sync/reset and isolation harness

The upstream contract was rechecked against `http_bot.py` and
`dev-docs/platforms/http-bot.md`:

- `/sync` routes an inbound message through the normal pipeline, collects
  reply parts for that session, replaces earlier cumulative snapshots for an
  open streamed reply, and returns after a final reply plus listener completion
  (bounded by the configured timeout). It permits one in-flight sync per
  session; timeout does not cancel the running pipeline task.
- `/reset` requires a session ID and optional person/group type. Upstream
  reset is scoped by a trusted execution context, bot UUID, and launcher ID;
  it resets Runner context/history while retaining monitoring records. It
  does not promise to cancel an active task.

The Jusoor additions are deliberately a **synthetic in-memory model**, not an
implementation of those live operations:

- `langbot_session_lifecycle.py` models sync reply collection (including replacement
  of cumulative stream snapshots), a bounded session snapshot, and scoped reset
  for tests only. It stores no durable history and performs no network or database access.
- The registry key includes a `trusted_scope_ref` supplied by the trusted
  caller, plus session type and session ID. The scope is never accepted from
  the inbound payload. The real gateway must derive organization membership
  from authenticated server-side identity before passing any scope.
- Reset removes only the exact synthetic key. Tests cover same-ID sessions
  across two trusted scopes, unrelated session isolation, untrusted
  organization/role claims, bounded state, and reset of one scope without
  affecting another.
- This mock's snapshot is test state, **not** the exact upstream `/sync`
  HTTP response envelope. It does not reproduce LangBot's runtime concurrency,
  runner context, monitoring retention, active-task behavior, or callback queue.

No HTTP route, LangBot process, Supabase access, real tenant identity, persistent
session store, production reset, or business write has been added.
