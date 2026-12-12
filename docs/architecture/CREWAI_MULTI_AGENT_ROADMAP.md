# Jusoor Multi-Agent Architecture Roadmap

## Phase 1 — isolated engine scaffold (current)
- Python service under `services/ai-engine`.
- Five constrained specialist roles.
- Mock execution and optional lazy CrewAI adapter.
- Token-protected task endpoint; disabled by default.
- No database access or external side effects.
- Unit/API safety tests.

## Phase 2 — identity and policy gateway
- Complete the existing identity/RLS remediation plan first.
- Introduce a server-side gateway that validates the authenticated user, organization, role, and resource scope on every request.
- Never expose Supabase service-role credentials to the browser or agent process.
- Agents receive narrowly scoped, typed tools through the gateway only after security review.

## Phase 3 — coordinated workflows
- Add CrewAI Flow orchestration for multi-step work.
- Define explicit input/output schemas, timeouts, retries, idempotency, and human approval checkpoints.
- Separate read-only analysis from proposed mutations.
- Require approval for messages, beneficiary changes, financial records, assignments, and operational status changes.

## Phase 4 — observability and governance
- Append-only server-side audit records with actor, request ID, agent role, model/provider, policy decision, and approval reference.
- Redact secrets and personal data from prompts, logs, and reports.
- Add quotas, rate limits, retention policy, and abuse monitoring.

## Phase 5 — integration and validation
- Contract tests against a non-production environment.
- Threat model and authorization tests for cross-organization access.
- Offline/poor-connectivity behavior and graceful degradation.
- No live rollout until tests, backup/restore, and operational ownership are verified.

## Cost and release gates
- The CrewAI library is open source, but model inference and hosting may cost money.
- Keep mock mode as the default until a specific provider, model, runtime, and budget are approved.
- No paid Supabase branch, paid model, hosting, deployment, production schema change, PR merge, or production release is authorized by this roadmap.
