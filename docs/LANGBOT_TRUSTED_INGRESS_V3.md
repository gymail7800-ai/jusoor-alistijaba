# LangBot Trusted HTTP Bot Ingress — Jusoor V3

## Status

Development-branch source and synthetic tests only. The router is not mounted
in a running service. No LangBot instance, webhook, database, Supabase project,
secret store, or production environment was accessed or changed.

## Route

`POST /internal/langbot/bots/{bot_ref}`

Required headers:
- `Content-Type: application/json`
- `X-LB-Timestamp`
- `X-LB-Signature` in `sha256=<64 lowercase hex>` format
- `X-LB-Idempotency-Key` (optional upstream hint; format-validated when present)

The route checks the bot reference against a server-configured allowlist, reads
at most 1 MiB of raw request bytes, verifies HMAC-SHA256 over the exact
`timestamp + "." + raw_body` bytes and enforces the existing ±300 second window
before parsing JSON. Redirects or external network calls are not involved.

The JSON parser rejects duplicate object keys. The strict inbound schema allows
plain-text segments only and requires a sender ID. Extra role, organization,
identity, and arbitrary message fields are rejected.

## Identity and privacy

The inbound sender ID is used only within the request to compute the
platform/bot-scoped HMAC actor digest. The queued event contains the digest,
not the raw sender ID. The event ID is a SHA-256 digest over a versioned namespace, bot reference,
timestamp, and exact raw body. Replay identity is deliberately derived only
from material covered by LangBot's HMAC; the optional idempotency header is not
covered by that signing format and is never trusted as an authentication input. Message text and session
reference are retained in the queue event; the sink must apply data retention,
encryption, access controls, and audit requirements before production use.

No Supabase JWT is assumed. This is channel authentication, not proof that the
sender has a Supabase account or active organization membership. Before any
protected business operation, a separate server-side identity binding and
membership lookup must map the actor digest to an active membership. No
business action or agent execution is performed by this ingress route.

## Durable idempotency boundary

The injected `DurableInboundEventSink.accept_once(event_id, event)` must
atomically insert the event and enforce a unique constraint on `event_id`
inside one database/queue transaction. It must be shared across all app
instances. Returning `False` means duplicate; the HTTP response remains
generic 202. If the sink fails, the route returns 503 and does not claim success.

The repository intentionally contains no production sink implementation,
in-memory production fallback, database connection, or queue credentials.
The test sink is in-memory and exists only inside tests. A real implementation
needs a reviewed schema/migration, least-privilege server role, retention,
encryption, and operational monitoring.

## Secret and deployment requirements

- `secret_resolver` must retrieve the per-bot inbound secret from a server-side
  secret manager. Never place secrets in source, client settings, logs, or fixtures.
- `allowed_bot_refs` must be a deployment-owned allowlist; never derive it from
  request data or auto-register bots.
- Configure ingress TLS, private network exposure, request-body limits at the
  reverse proxy, distributed rate limiting, secret rotation, and alerting.
- Do not log raw request bodies, signatures, sender IDs, message text, or secrets.
- Verify upstream LangBot version and its exact signing contract before enabling.
- Keep outbound callback URL fixed in server configuration and use a separately
  reviewed outbound signing secret; no callback sender is included here.

## Verification scope

Tests cover valid signatures, altered body, stale timestamp, unknown bot,
missing idempotency key, missing sender, duplicate JSON keys, strict extra-field
rejection, HMAC actor hashing, duplicate suppression, and sink failure.

These are FastAPI tests with an in-memory test sink and synthetic payloads.
They do not prove a live LangBot integration, durable database idempotency,
Supabase membership resolution, queue processing, callback delivery, or
production security.


## PostgreSQL durable inbox extension

The `PostgresLangBotEventSink` source adapter now implements the durable `accept_once` contract with a parameterized `INSERT ... ON CONFLICT DO NOTHING`. The dedicated `jusoor_langbot_ingress` role in the draft schema has INSERT-only access. The adapter runs synchronous DB-API work in a worker thread and requires an injected connection factory. An ephemeral PostgreSQL 16 CI workflow checks the schema grants and exercises real database duplicate suppression with synthetic records. This remains a draft and CI-only; no live database has been changed. The queue worker/lease/retry lifecycle is still unimplemented.

## Durable queue worker — development-only extension

`PostgresLangBotQueueRepository` and `LangBotQueueWorker` implement a separate
server-side consumer boundary. The repository claims one event at a time with
`FOR UPDATE SKIP LOCKED`, increments attempts atomically, and assigns a
bounded lease. Expired leases can be reclaimed; a stale worker cannot
acknowledge or retry an event after another worker has acquired its lease.
Retries store only a fixed error code and are capped by a configurable
`max_attempts` (1–20). Expired jobs at the attempt limit are terminalized
as failed.

The `jusoor_langbot_worker` role is NOLOGIN/BYPASSRLS and receives column-scoped
SELECT over the event envelope and lifecycle columns, plus column-scoped
UPDATE over status/attempt/lease/error fields only. It has no INSERT, DELETE,
full-table SELECT, or message-text UPDATE. The ingress role remains insert-only.
Both roles must be granted only to dedicated server-side logins; never to
browser clients, `anon`, `authenticated`, `service_role`, or agents.

The worker calls only an injected handler and does not itself invoke CrewAI,
tools, business workflows, or beneficiary operations. The handler must still
perform trusted identity binding, active membership and action-specific
authorization checks before any future protected operation. The current
handler interface is an integration seam, not an authorization implementation.
No worker process, scheduler, database login, migration, live database, or
deployment has been created or activated. PostgreSQL CI exercises synthetic
events against an ephemeral PostgreSQL service only.

The worker service generates a fresh cryptographically unpredictable lease token for each processing attempt; callers do not supply or reuse lease tokens. Direct repository use is an internal adapter contract and must likewise use a fresh random token per claim.
