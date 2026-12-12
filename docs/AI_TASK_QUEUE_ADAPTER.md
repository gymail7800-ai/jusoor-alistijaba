# AI task queue adapter — development contract

**Status:** implemented adapter and disposable-database integration tests; not mounted or running as a background worker.

## Runtime boundary

- The adapter is `jusoor_ai_engine.postgres_ai_task_queue.PostgresAITaskQueueRepository`.
- It accepts an injected connection factory only. The host must provide a private connection that assumes the dedicated `jusoor_ai_task_worker` NOLOGIN role.
- It is deliberately not imported by the public FastAPI application, does not create connections itself, and does not start a worker loop.
- Queue payloads are restricted to synthetic data or opaque references. Never place beneficiary names, phone numbers, identity documents, exact locations, access tokens, or credentials in payloads or error strings.

## Operations

- `claim_one`: uses `FOR UPDATE SKIP LOCKED`, creates a fresh UUID lease token, increments attempts, and appends a `leased` event in the same transaction.
- `complete`: succeeds only when task ID, worker reference, and current lease token all match.
- `retry`: accepts a fixed allowlist of error codes, applies capped exponential backoff, and moves exhausted work to `dead_letter`.
- Expired leases are reclaimed. If the attempt budget is already exhausted, the task is moved to `dead_letter` with an append-only event.
- `cancel`: only cancels tasks that have not been leased.

A stale worker cannot complete or retry a task after a new lease has been issued. Do not hold a database transaction open while invoking a model or external service.

## Verification

The GitHub Actions disposable PostgreSQL job applies the draft migration, checks its privilege/RLS contract, then tests:
- claim and completion;
- rejection of stale or mismatched lease tokens;
- concurrent claims by two workers;
- bounded retry and dead-letter behavior;
- exhausted lease recovery.

These tests do not establish production readiness, external provider safety, or real-world load characteristics.

## Activation gates

Before a worker can be enabled, a separately reviewed host adapter must provide:
1. a dedicated secret-managed connection factory and verified effective database role;
2. bounded concurrency, shutdown handling, health/metrics, and a kill switch;
3. task-type allowlists and per-task authorization;
4. redacted logs, retention limits, and operational alerts;
5. an independent review of the task producer and every task handler.

No Supabase migration, Render deployment, live data access, external messaging, or paid service is part of this change.