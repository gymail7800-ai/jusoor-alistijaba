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
