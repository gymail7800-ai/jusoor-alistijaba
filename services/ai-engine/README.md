# Jusoor AI Engine

An isolated Python service for approval-gated analysis and the trusted internal gateway. The browser application is not given database credentials or write-capable agent tools.

## Safety defaults

- AI orchestration is disabled by default: `AI_ENGINE_ENABLED=false`.
- AI mode defaults to `mock`; mock results explicitly report that no external action occurred.
- Trusted gateway ingress is independently disabled by default: `JUSOOR_GATEWAY_ENABLED=false`.
- No Supabase service-role key, database password, HMAC key, or provider key belongs in Git, browser code, task context, or logs.
- CrewAI agents have no database, browser, messaging, or write tools. Provider usage may incur charges; keep CrewAI disabled until provider and budget are explicitly approved.
- Consequential gateway actions require a separately authorized human approval and are durably queued; they are not dispatched inline.

## Local development

Python 3.10–3.13 is supported.

```bash
cd services/ai-engine
python -m venv .venv
. .venv/bin/activate
pip install -e ".[test]"
pytest
uvicorn jusoor_ai_engine.main:app --host 127.0.0.1 --port 8090
```

## Trusted gateway integration

The gateway can be mounted into the AI Engine ASGI application without embedding credentials or database setup in the application package.

Set the following only in the private server environment:

- `JUSOOR_GATEWAY_ENABLED=true`
- `JUSOOR_GATEWAY_RUNTIME_FACTORY=package.module:build_gateway_runtime`

The configured factory is trusted deployment code. It receives the immutable `Settings` object and must return `GatewayRuntimeDependencies` from `jusoor_ai_engine.gateway_bootstrap`. That bundle must contain:

1. A Supabase JWT verifier pinned to the exact project Auth issuer and `authenticated` audience; only approved asymmetric signatures are accepted.
2. A `PostgresTrustedIdentityResolver` that checks the active channel binding and active organization membership.
3. A `PostgresChannelSessionRepository` using the dedicated `jusoor_channel_session` database role.
4. Separate HMAC hashers for actor references and upstream session identifiers; each key must be at least 32 random bytes and loaded from the host's secret manager.
5. A server-side `GatewayExecutionService` with trusted record-access checks, data classification, approval authority, and a fixed allow-listed dispatcher.

The database connection adapter must use a dedicated login principal that is allowed to `SET ROLE jusoor_channel_session`, set that role on every new connection, and verify `SELECT current_user` before handing the connection to a repository. Do not use a `postgres` superuser or broad `service_role` connection string for the gateway. The login principal and its password must be provisioned outside source control; the password belongs only in the private runtime secret manager.

The factory path is executable deployment configuration. Restrict who can change it. If the gateway is enabled but the factory is missing or invalid, application startup fails closed. If the gateway flag is false, no gateway middleware or execution route is mounted.

The web adapter derives its pseudonymous actor and session identifiers only from a verified Supabase JWT. Telegram and HTTP-bot ingress still require their own upstream signature-verifying adapters; they must not reuse the web adapter or trust client-supplied channel fields.

### Execution semantics

- The authenticated request is resolved against the current active binding, membership, and durable session on every call.
- Organization, role, record scope, data classification, and approval status are resolved server-side.
- Consequential actions require a distinct eligible human approver and are queued for the durable worker.
- The dispatcher must enforce provider-side idempotency. A queued result is not proof that an external action completed.
- Never enable a dispatcher until it is bound to the actual Jusoor domain repository and its write policy has been reviewed.

## AI analysis API

- `GET /health` — liveness and non-secret configuration status.
- `POST /v1/tasks` — advisory analysis; requires `Authorization: Bearer <private-token>`.
- `POST /v1/integrate/triage-and-notify` — existing integration bridge; remains subject to its own approval and configuration gates.
- `POST /internal/gateway/execute` — mounted only when the trusted gateway runtime is explicitly configured.

Example advisory request:

```json
{
  "role": "oversight",
  "objective": "Review the proposed access-control matrix",
  "context": { "scope": "synthetic policy example only" }
}
```

## Phase boundaries

A configured gateway runtime is a server-side integration boundary, not permission to deploy it publicly. Keep it behind private ingress. Passing unit or integration tests does not prove that a deployment's secret manager, database login, domain dispatcher, or human approval operations are configured correctly.

## Digital company mock planner

- `POST /v1/company/plan` — token-protected, deterministic six-department planning prototype.
- The route is available only when the engine is explicitly enabled and `AI_ENGINE_MODE=mock`.
- It does not invoke an LLM, CrewAI, n8n, Supabase, external APIs, or outbound messaging.
- All assignments remain `planned`; record mutation, contacting people, and external-service calls are disabled.
- Human approval is always required. The deployment defaults remain disabled.
- See `docs/integrations/DIGITAL_COMPANY_MOCK_PILOT.md`.


## Humanitarian synthetic MVP

- `GET /v1/humanitarian/demo/overview` — protected, read-only dashboard with two fictional cases.
- `GET /v1/humanitarian/demo/cases/{case_id}` — lookup of fixed demo IDs only.
- Both routes require a private bearer token, an explicitly enabled engine, and `AI_ENGINE_MODE=mock`.
- No intake submission, personal-data fields, database, uploads, external referrals, messaging, or aid delivery is available in this phase.
- Need levels are unverified indicators; referrals remain drafts and assistance remains proposed. Human review is mandatory.
- See `docs/humanitarian/HUMANITARIAN_SYNTHETIC_MVP.md` for the workflow and preconditions before any real-person pilot.
