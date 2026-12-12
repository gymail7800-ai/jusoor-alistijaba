# Jusoor Autonomous Operating Architecture (Development Proposal)

**Status:** design baseline only; development branch / PR #49.
**Runtime state:** AI engine, gateway, workers, outbound messaging, and financial execution remain disabled.
**Data rule:** synthetic fixtures only. No real displaced-person records in tests, prompts, logs, or CI artifacts.

## 1. Product direction

Jusoor is a remote-only displaced-person registration and case-intake website. It is not, in this target architecture, a field-delegate marketplace, supplier marketplace, delivery-management platform, or donor-funding execution console. Legacy modules may be retained only when they directly support safe registration, case review, aggregate reporting, or audited resource planning; otherwise they are marked legacy and excluded from the new user journey.

The public experience must be mobile-first, Arabic RTL, low-bandwidth tolerant, and accessible. A registrant can submit a request remotely, receive a reference number, correct missing information, check status, and appeal or request correction. The site must not imply that offline browser storage is a secure submission or that a request was received before the server confirms durable storage.

## 2. Five foundational systems

### A. AI Executive Director / Orchestrator

- Converts the approved operating policy into bounded work orders.
- Assigns work to specialist agents using least-privilege capabilities.
- Tracks queue health, service objectives, workload, and unresolved exceptions.
- Cannot grant itself permissions, edit policy, override a deny decision, approve its own action, or authorize money movement.
- Uses deterministic workflow state and signed policy versions; LLM output is advisory input, never the source of authorization.

### B. AI Staff / Specialist Agent System

Initial six specialist roles (logical roles, not six separately hosted paid services):

1. **Registration Intake Agent:** validates field formats and required fields; never invents missing facts.
2. **Completeness Agent:** identifies missing, inconsistent, or unreadable information and requests correction using approved templates.
3. **Duplicate Triage Agent:** calculates similarity signals, records evidence and uncertainty, and routes possible matches for further review; similarity alone never proves fraud or triggers rejection.
4. **Needs Classification Agent:** maps declared needs to a versioned taxonomy and records the source fields supporting each classification.
5. **Beneficiary Communications & Donor Reporting Agent:** prepares messages from approved templates and produces aggregate, de-identified donor reports. External sending stays disabled until separately approved.
6. **Resource & Finance Analyst Agent:** analyses aggregate budgets, forecasts scenarios, and proposes resource allocations. It has no payment credentials and cannot initiate transfers.

Governance and continuity are foundational control services around all six roles, not optional agents that can be bypassed.

### C. Deterministic Decision Engine

- Applies versioned, published rules to verified facts.
- Produces a decision record with rule version, input provenance, reason codes, confidence/uncertainty, timestamp, and policy outcome.
- Separates completeness, possible-duplicate signal, needs category, priority band, eligibility-for-next-step, and final adverse outcome; these are not interchangeable.
- May automate objective, reversible workflow decisions (format validation, completeness status, queue routing).
- Must not let an LLM alone make a final rejection, fraud finding, or loss-of-assistance decision. Ambiguous or adverse cases enter a documented review/appeal path; the applicant can correct factual errors and challenge a suspected duplicate.
- No model-generated facts. Every material claim must point to a submitted field, trusted system record, or explicit inference label.

### D. Governance, Audit & Monitoring

- Enforces role/capability allowlists independently of agent prompts.
- Logs agent identity, task, policy/model version, data references, tool calls, reason codes, before/after state, and outcome; never log secrets or unnecessary personal data.
- Monitors false-positive duplicate flags, unequal error rates, drift, unusual access, prompt injection, data exfiltration attempts, and repeated failed actions.
- Uses privacy-minimized and pseudonymous identifiers in operational telemetry.
- Supports registrant correction, appeal, access/correction requests, and a traceable case history.
- A governance policy change cannot be authored and self-approved by the same agent.

### E. Resilience & Continuity

- Durable queues, idempotency keys, bounded retries with backoff, dead-letter queues, lease expiry, and reconciliation for unknown outcomes.
- Circuit breakers and automatic pause on authorization failures, schema mismatch, unusual error spikes, duplicate dispatch, suspected data leakage, or audit-write failure.
- Fail closed: if identity, policy version, data provenance, audit persistence, or authorization cannot be verified, do not perform the action.
- Recovery replays only idempotent work and rechecks current authorization before every consequential step.

## 3. Autonomy and permission matrix

| Capability | Automation boundary |
|---|---|
| Receive remote registrations | Autonomous after server-side validation and durable receipt |
| Check completeness and request corrections | Autonomous using approved templates |
| Detect possible duplicates | Autonomous signal generation with evidence; no automatic fraud label or adverse rejection |
| Classify declared needs | Autonomous under a versioned taxonomy; retain provenance and uncertainty |
| Communicate case status | Approved templates and event allowlist; outbound channel activation requires separate approval |
| Prepare donor reports | Autonomous aggregate/de-identified reports; disclosure policy enforced |
| Manage agent tasks and routine operations | Autonomous within quotas, allowlists, and reversible workflow actions |
| Analyse budgets | Autonomous analysis on authorized aggregate data |
| Propose resource allocation | Autonomous scenario and recommendation generation; no money movement |
| Final rejection / adverse eligibility | Not delegated to an LLM alone; documented rule basis plus meaningful appeal/correction route |
| Payments and transfers | Separate financial authorization, limits, segregation of duties, reconciliation, and independently authorized payment rail; no agent-held credentials |

## 4. Registration data lifecycle

1. Display a plain-language notice before collection: purpose, required fields, optional fields, retention, sharing, and correction/appeal routes.
2. Collect only fields necessary for registration and needs assessment. Avoid precise location unless strictly necessary; do not collect sensitive documents by default.
3. Validate input server-side, normalize safely, assign a random case reference, and confirm only after a durable database commit.
4. Encrypt data in transit and at rest; isolate identity/PII from operational case metadata; apply tenant and role-level authorization at the database layer.
5. Give each agent only the minimum fields required for its task; mask identifiers in prompts and traces.
6. Preserve source provenance and append-only decision/audit events. Corrections create a new version; they do not silently rewrite history.
7. Apply a documented retention/deletion schedule and secure export/access process. Backups and logs follow the same privacy policy.

## 5. Technical architecture boundaries

- **Web:** mobile-first remote registration, applicant status/correction/appeal, administrative aggregate dashboard.
- **API:** authenticated ingress, server-side validation, rate limits, idempotent submission, strict schemas.
- **Case service:** authoritative case state machine and provenance store.
- **Workflow/orchestrator:** durable queue and deterministic task state; agents cannot call one another with unrestricted tools.
- **Policy service:** versioned rules, reason codes, authorization decisions, and appeal transitions.
- **Agent runtime:** tool-scoped workers with timeouts, token/data budgets, no direct database superuser access, and no arbitrary network access.
- **Audit/observability:** append-only events, privacy-minimized metrics, alerts, and incident pause controls.
- **Data layer:** separate PII and case domains, RLS/least privilege, encrypted secrets, synthetic CI fixtures.

The existing gateway approval/outbox work in PR #49 is a useful security primitive for consequential actions, but it is not itself the autonomous operating system. It must remain disabled until a complete trusted runtime, authorization, schema parity, and operational review exist.

## 6. Required state machines

### Registration
draft → submitted → received → completeness_check → awaiting_applicant_correction → ready_for_assessment → assessment_in_progress → outcome_recorded

Terminal or adverse outcomes must preserve reason codes and a correction/appeal route. A duplicate candidate moves to possible_duplicate_review, not directly to rejected.

### Agent task
queued → claimed → running → succeeded | retry_wait | dead_letter | blocked

Every transition is idempotent and audited. A task may not move from blocked to running without a fresh authorization check.

### External effect
proposed → policy_checked → independently_authorized → queued → dispatched → reconciled

No external effect is enabled in this proposal. Unknown delivery outcomes require reconciliation, not blind resend.

## 7. Delivery phases and acceptance gates

1. **Phase 0 — Align product:** make remote registration the only primary journey; inventory and label legacy features; update README and user-facing copy.
2. **Phase 1 — Registration foundation:** server-side receipt, schema validation, applicant correction, consent/notice, privacy model, and synthetic end-to-end tests.
3. **Phase 2 — Deterministic workflow:** completeness, taxonomy, duplicate signals, provenance, and appeal state machines.
4. **Phase 3 — Agent simulation:** six roles in mock mode using synthetic data, explicit capability contracts, deterministic test doubles, and audit events.
5. **Phase 4 — Governance and resilience:** policy tests, fairness/false-positive monitoring, circuit breakers, retry/dead-letter/reconciliation, and incident runbooks.
6. **Phase 5 — Controlled integrations:** only after separate approval for provider, cost, secrets, database migration, external messaging, payment rail, or deployment.

Acceptance requires: no real PII in fixtures; authorization tests for every capability; no LLM-only adverse decisions; no agent payment capability; appeal/correction coverage; audit-write failure stops consequential work; retries are idempotent; all CI gates green; and explicit approval before any live integration.

## 8. Non-goals and safeguards

- No field operations, supplier marketplace, donor transaction execution, or Telegram dispatch in the new public registration journey.
- No CrewAI live dispatch, external model provider, paid infrastructure, production migration, secret creation, or deployment as part of this design-only change.
- No unrestricted autonomous authority, self-modifying policy, self-approval, hidden scoring, or untraceable adverse outcome.
- No claim that AI-only operations remove the need for accountable governance. The system can avoid routine human work while preserving independent review and applicant recourse for high-impact outcomes.

## 9. Current implementation status

This document defines the target design; it does not claim that these capabilities are implemented. Existing PR #49 gateway/session/approval code is a development-only foundation. CI failures must be resolved before treating even that foundation as verified. Live Supabase, Render, external channels, payment systems, and production remain untouched.
