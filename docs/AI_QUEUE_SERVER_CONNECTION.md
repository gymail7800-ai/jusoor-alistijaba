# AI task queue server connection

## Current scope
The Python service now has a server-only enqueue endpoint and a separate opt-in worker:
- producer connections assume `jusoor_ai_task_producer`;
- worker connections assume `jusoor_ai_task_worker`.

Both database roles are `NOLOGIN`, `NOBYPASSRLS`, and have narrow grants and role-scoped RLS policies. A future runtime login must be separately provisioned and granted membership in exactly one of these roles. Never connect as `postgres` or `service_role` for queue work.

## Required private runtime variables
- `AI_QUEUE_INGRESS_ENABLED=false` until service authentication and database access are provisioned.
- `AI_QUEUE_INGRESS_TOKEN`: private service-to-service bearer token.
- `JUSOOR_AI_QUEUE_PRODUCER_DSN`: private connection string for a login that is a member only of `jusoor_ai_task_producer`.
- `AI_QUEUE_WORKER_ENABLED=false` until deployment and tests are approved.
- `JUSOOR_AI_QUEUE_WORKER_DSN`: private connection string for a login that is a member only of `jusoor_ai_task_worker`.
- `JUSOOR_AI_QUEUE_WORKER_REF`: optional non-secret worker identifier.

The connection factory forces TLS and uses transaction-scoped `SET LOCAL ROLE`. It checks the effective database role before returning a connection. DSNs and bearer tokens must be injected by a secret manager and must never be committed, printed, or placed in browser configuration.

## Enqueue contract
The internal endpoint is `POST /v1/internal/ai-tasks`. It is disabled unless the explicit ingress flag, token, and producer DSN are all configured. It requires a constant-time checked bearer token and strict schema validation. Only `jusoor.agent.dispatch` is enabled in this phase. Its payload is restricted to a synthetic classification, a `SYN-` record reference, one of the six department codes, and an action code. Idempotency keys prevent duplicate task creation. No names, phone numbers, precise locations, case notes, or beneficiary records are accepted.

## Worker contract
The worker uses atomic claim/lease/retry/dead-letter operations and an explicit handler registry. The included handler only exercises the six-department coordinator with synthetic records and writes a digest reference; it does not call an LLM, access beneficiary tables, send messages, or perform business actions. Unregistered task types and non-synthetic payloads are dead-lettered.

Start command for a separately approved development worker:
`python -m jusoor_ai_engine.queue_worker`

The worker refuses to start unless `AI_QUEUE_WORKER_ENABLED=true` and a worker DSN is supplied. It is not started by FastAPI and is not configured as a Render service in this change.

## Activation blocker
The database currently has NOLOGIN producer/worker roles but no dedicated login identities. Creating credentials and injecting them into Render are separate security-sensitive operations and are intentionally not performed here. No deployment, secret update, production change, or paid resource is included.
