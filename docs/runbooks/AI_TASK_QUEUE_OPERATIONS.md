# Jusoor AI durable task queue

**Status:** development-only schema and operating contract. The migration is not applied to Supabase and no worker is deployed.

## Separation of concerns

- `gateway_execution_outbox` remains the approval-gated lane for external actions.
- `jusoor_ai_tasks` is an internal work queue for bounded, retryable agent tasks.
- Queue payloads may contain synthetic fixtures or opaque record references only. Do not place beneficiary names, phone numbers, identity documents, precise locations, tokens, or credentials in payloads or error messages.
- The public website and browser clients receive no direct access to either queue table.

## Lifecycle

`queued → leased → succeeded`

`queued → leased → retry_wait → leased`

`retry_wait → dead_letter` after the attempt limit; a task may also be cancelled before execution.

A worker should claim work inside a short database transaction using `FOR UPDATE SKIP LOCKED`, set a fresh random lease token and bounded lease expiry, increment the attempt count, append a `leased` event, and commit before doing work. This prevents two workers from owning the same task. Never hold a database transaction open while calling an AI provider or external service.

On completion, update the task only when both task ID and lease token match. Clear all lease fields and append a terminal event in the same transaction. A stale worker whose lease was replaced must not overwrite the new owner's result.

When a lease expires, the recovery loop should lock the expired row, clear the lease, and either:
- set `retry_wait` with a bounded exponential delay and append `lease_expired` / `retry_scheduled`; or
- set `dead_letter` and `finished_at` when attempts are exhausted.

Use jitter and a global concurrency limit in the worker. Do not retry an uncertain external side effect blindly; external publishing/payment/messaging belongs in the approval-gated outbox with provider reconciliation.

## Security boundary

- Producer role: enqueue only and read minimal idempotency status.
- Worker role: read task content and update lifecycle fields only.
- Event rows: insert-only; no update/delete grant.
- `anon`, `authenticated`, and `service_role` receive no direct table grants.
- Both tables use RLS and FORCE RLS; dedicated NOLOGIN service roles have only the grants required by their worker/producer adapters.

The migration intentionally defines no login credentials, no secrets, no network functions, and no automatic worker. A separately reviewed server-side adapter must assume the dedicated database role with narrowly scoped credentials before any runtime is enabled.

## Verification and activation gates

The GitHub Actions migration-contract job creates a disposable PostgreSQL instance, applies this migration, and checks catalog-level grants, RLS, lifecycle constraints, and append-only event privileges. It does not prove application-level concurrency behavior or production RLS integration.

Before enabling a worker, add integration tests for concurrent claims, lease expiry, stale-token completion rejection, retry backoff, dead-lettering, cancellation, and idempotent enqueue. Then review the worker's secret handling, observability redaction, quotas, kill switch, and data-retention policy. Production application requires separate explicit approval.
