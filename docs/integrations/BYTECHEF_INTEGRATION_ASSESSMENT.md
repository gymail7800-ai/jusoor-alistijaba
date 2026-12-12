# ByteChef Integration Assessment for Jusoor AI

**Date:** 2026-12-12  
**Status:** Architecture assessment only — no runtime integration or deployment  
**Target:** `feat/bytechef-integration-assessment` based on `jusoor-v3-development`

## Executive decision

ByteChef is a plausible **workflow automation layer** beside Jusoor AI Engine, not a replacement for the existing engine, CrewAI, Supabase, or the Jusoor authorization gateway.

Recommended direction: keep ByteChef as an optional, separately hosted Community Edition service and integrate it only through a narrow, authenticated Jusoor gateway after the identity and authorization work is complete. Do not embed ByteChef source into the Jusoor repository or connect it directly to Supabase.

No ByteChef service is created by this assessment. No paid plan, provider key, new database, Supabase change, Render change, real beneficiary data, or production action is authorized.

## Evidence reviewed

### Jusoor repository

Reviewed the current repository's AI Engine and architecture material:

- `services/ai-engine/README.md`
- `services/ai-engine/jusoor_ai_engine/main.py`
- `services/ai-engine/jusoor_ai_engine/config.py`
- `services/ai-engine/.env.example`
- `docs/AI_MULTI_AGENT_ARCHITECTURE.md`
- `docs/CREWAI_MULTI_AGENT_ROADMAP.md`

Current design already provides:

- An isolated Python/FastAPI AI Engine.
- Five advisory CrewAI specialist roles (operations, data, response, oversight, reporting).
- Disabled-by-default and mock-by-default settings.
- A bearer-token-protected task endpoint.
- No agent-provided Supabase client, database credentials, browser, messaging, or write-capable tools.
- Explicit roadmap gates for verified user identity, organization membership, scoped tools, approvals, auditability, and cost approval.

Important implementation caveat: the current HTTP service is a scaffold and is not yet connected to the live Jusoor V3 identity gateway or Supabase. A bearer token alone is not end-user or tenant authorization. The integration must not treat it as such.

### ByteChef repository and documentation

Reviewed ByteChef's README, root license, Docker Compose example, workflow/agent documentation, MCP references, human-approval documentation, and self-hosting guidance.

Relevant capabilities:

- Visual workflow orchestration and durable workflow execution.
- AI Agent workflow nodes with model, memory, RAG, guardrails, and tools.
- Tools can include component actions, scripts, other workflows, external MCP tools, and other agents.
- Human approval steps can pause a run and resume it after a decision.
- Self-hosted Community Edition is available; PostgreSQL is the recommended persistent deployment.
- Core code outside `server/ee/` and `client/src/ee/` is Apache 2.0. Those EE paths are under ByteChef's Enterprise License.

Documentation distinction to preserve: ByteChef's external MCP Client, workflow MCP Server, and management MCP server are separate capabilities. The management MCP documentation currently labels that management server as unavailable in the latest release ("Coming soon"). Do not assume it is a released management API or base this integration on it.

## Fit assessment

| Area | ByteChef contribution | Jusoor boundary |
|---|---|---|
| Workflow orchestration | Visual branching, retries, schedules, approvals, durable runs | ByteChef coordinates approved workflow steps; it does not own case eligibility or aid decisions |
| AI agents | Agent nodes, tools, memory, RAG and guardrails | Jusoor AI Engine/CrewAI remains the specialist analysis layer initially |
| Integrations | Broad connector catalogue and external MCP client | Only allowlisted gateway tools; no direct beneficiary, finance, Telegram, or Supabase credentials |
| Human review | Pause/resume approval workflow | Jusoor's server-side roles and approval ledger remain authoritative |
| Execution history | Workflow run/task history | Jusoor must retain its own actor, tenant, policy, approval and correlation audit records |
| Tenant isolation | ByteChef has deployment/edition-specific tenancy features | Do not rely on Community Edition as the Jusoor multi-tenant security boundary |

## Recommended target architecture

```text
Jusoor V3 UI
    |
    v
Jusoor API / verified identity + membership + policy gateway
    |                         |
    | advisory task            | allowlisted, approved workflow request
    v                         v
Jusoor AI Engine          ByteChef (optional workflow service)
    |                         |
    | analysis result          | deterministic steps / pause for review
    +------------+------------+
                 |
                 v
       Jusoor approval + audit boundary
                 |
                 v
       Explicitly authorized handlers
       (not enabled in this assessment)
```

Rules:

1. Browser clients never call ByteChef directly with privileged credentials.
2. ByteChef never connects directly to the Jusoor production or development Supabase database.
3. ByteChef receives synthetic or minimized, non-sensitive data only during evaluation.
4. Every future gateway request must carry a verifiable actor identity, organization scope, role decision, request ID, purpose, and expiry. A static shared bearer token is not a substitute.
5. Tool allowlists are deny-by-default. No generic SQL, arbitrary HTTP, shell, file-system, Telegram, financial, or beneficiary mutation tools.
6. Approval is checked by Jusoor server-side authorization and recorded in the Jusoor approval ledger; a ByteChef UI approval alone does not authorize a sensitive Jusoor operation.
7. Retries and callbacks require idempotency keys, replay protection, bounded timeouts, and explicit terminal-state handling.
8. Secrets are stored only in a private secret manager/runtime configuration, never in Git, workflow exports, prompts, or browser code.

## Integration options

### Option A — Documentation and contract-only (recommended first)

Document workflow boundaries, event schemas, approval semantics, threat model, and connector allowlist. No ByteChef process or external call. Lowest risk and no runtime cost.

### Option B — Isolated mock proof of concept (next, only after review)

Run ByteChef in a disposable, isolated environment outside production, using synthetic fixtures and no provider credentials. Demonstrate one harmless workflow: receive a synthetic task, classify/route it, pause for a human review, and return a draft result. Keep all outbound connectors disabled except local test fixtures.

Do not use the existing Render AI Engine service or Supabase project as a host for ByteChef without a separate resource and capacity review. Do not provision a new Render service or database without explicit cost/resource approval.

### Option C — Authenticated gateway integration (later)

Only after Jusoor identity, membership, RLS and server-side authorization are complete and tested:

- Define a versioned, typed gateway contract.
- Authenticate each call with short-lived, audience-restricted credentials bound to a verified Jusoor actor and organization context.
- Provide a narrow set of read-only/draft tools.
- Persist approvals and audit records in Jusoor, not only in ByteChef.
- Test cross-tenant denial, replay, timeout, duplicate delivery, connector failure, and secret redaction.

### Option D — Embed or fork ByteChef (not recommended now)

This adds maintenance and licensing complexity and risks coupling Jusoor to ByteChef's UI/runtime. Evaluate only if a later product requirement justifies it. Keep EE-only paths out of any Apache-licensed derivative unless separately licensed.

## Security and operational risks

- **Authorization mismatch:** ByteChef workflow access is not a substitute for Jusoor's per-request actor/tenant/role authorization.
- **Credential exposure:** ByteChef stores connector credentials; encryption keys and persistent storage must be protected and backed up. Never copy sample/default database passwords or remember-me keys into a real deployment.
- **Workflow side effects:** A connector or script can send data externally or mutate systems. Disable broad connectors and scripts during the proof of concept.
- **Sensitive humanitarian data:** Do not place names, contact details, exact locations, case documents, or real beneficiary records in prompts, memory, workflow inputs, logs, or vector stores.
- **Approval confusion:** A workflow pause/approval does not independently establish that the approver is authorized under Jusoor policy.
- **Availability/cost:** A self-hosted service still consumes CPU, memory, database storage, backups, and maintenance. Model inference and some connectors may incur third-party charges.
- **Edition/licensing:** Keep integration limited to Apache 2.0 Community Edition capabilities unless a separate Enterprise license decision is made.

## Staged implementation plan

| Stage | Work | Exit criteria |
|---|---|---|
| 0. Assessment (this change) | Record fit, trust boundaries, license and release caveats | Reviewed plan; no runtime changes |
| 1. Contract design | Define typed request/result, actor context, idempotency, approval and audit contract | Threat-model review and schema tests |
| 2. Mock POC | Synthetic-only workflow; no external connectors, LLM key, or live DB | Repeatable tests; no network egress or side effects |
| 3. Gateway adapter | Authenticated calls through Jusoor gateway only | Positive and negative tenant/role tests; replay and timeout tests |
| 4. Controlled pilot | Narrow non-sensitive workflow and human review | Explicit owner, retention, rollback, monitoring and budget approval |
| 5. Production decision | Separate security, privacy, license and cost review | Written approval; never automatic from this plan |

## Explicit non-goals

- No deployment or Render service changes.
- No Supabase schema, RLS, Auth, role, or data changes.
- No change to `main`, no merge, and no production release.
- No CrewAI dispatch activation.
- No real beneficiary data or operational aid/referral execution.
- No paid model, subscription, or infrastructure provisioning.
- No ByteChef Enterprise-only code or feature dependency.

## Source references

- ByteChef repository: https://github.com/bytechefhq/bytechef
- ByteChef README and license: https://github.com/bytechefhq/bytechef/blob/master/README.md and https://github.com/bytechefhq/bytechef/blob/master/LICENSE
- ByteChef AI Agent docs: https://docs.bytechef.io/platform/automation/build/workflows/ai/agent
- ByteChef human-in-the-loop docs: https://docs.bytechef.io/platform/automation/build/workflows/human-in-the-loop
- ByteChef self-hosting docs: https://docs.bytechef.io/platform/use-bytechef/self-hosted
- ByteChef MCP server documentation: https://docs.bytechef.io/platform/settings/mcp-server
- Jusoor AI Engine and roadmap: `services/ai-engine/README.md`, `docs/AI_MULTI_AGENT_ARCHITECTURE.md`, `docs/CREWAI_MULTI_AGENT_ROADMAP.md`
