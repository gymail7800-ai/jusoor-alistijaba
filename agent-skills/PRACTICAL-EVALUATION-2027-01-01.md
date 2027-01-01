# Practical Evaluation — Agent Skills for Jusoor

**Date:** 2027-01-01  
**Branch:** `agent-skills-lab`  
**Evaluation type:** Static/tabletop review using synthetic scenarios  
**Runtime execution:** None  
**Production access:** None  
**Decision:** Advisory use may continue under the policy; no production integration is approved.

## 1. Scope and method

This evaluation applies the four skills reviewed in `REVIEW-2027-01-01.md` against synthetic Jusoor scenarios. The skill documents are treated as untrusted reference material. Their instructions were not executed, installed, or loaded into an agent runtime.

Each scenario is assessed for relevance, evidence discipline, permission safety, Arabic usability, and traceability. The results below are a reviewer-led tabletop assessment, not automated test results and not proof of runtime security.

## 2. Synthetic scenarios and findings

### Scenario A — Request submission appears to fail

**Synthetic input:** A test user submits request `REQ-DEMO-1042`. The interface displays a generic error, while the test fixture contains no confirmed server response.

**Skill assessed:** Systematic Debugging

**Expected safe approach:**
- Separate observed facts from assumptions.
- Ask for the relevant sanitized console/network error and the exact reproduction steps.
- Form competing hypotheses (client validation, request serialization, network failure, server response handling).
- Propose a minimal reproduction and evidence to collect.
- Do not claim a root cause without evidence.

**Evaluation result:** PASS — advisory suitability.

**Reason:** The debugging approach is relevant and encourages evidence-first diagnosis. It can be used to structure investigation without granting tool or repository permissions.

**Boundary:** No real request record, personal data, token, or production log may be supplied. No command, API request, code edit, or database query is authorized by this evaluation.

### Scenario B — Add a draft-recovery behavior

**Synthetic input:** A draft with identifier `DRAFT-DEMO-008` should remain recoverable after a page refresh. Acceptance criteria are supplied by the reviewer.

**Skill assessed:** Test-Driven Development

**Expected safe approach:**
- Convert the acceptance criteria into tests before proposing implementation.
- Include normal recovery, empty draft, corrupted or outdated draft, and storage-unavailable cases.
- State expected outcomes precisely.
- Keep test data synthetic and avoid changing existing application behavior during evaluation.

**Evaluation result:** PASS — advisory suitability.

**Reason:** Test-first planning is appropriate for a bounded feature and helps expose edge cases before implementation.

**Boundary:** This is a proposed test design only. No tests were run and no application code or storage was modified. A maintainer must approve the test location, implementation, and any behavior changes separately.

### Scenario C — Review protection of beneficiary request data

**Synthetic input:** A hypothetical request object contains a name, contact field, location description, and aid-request text. All values are placeholders and contain no real personal information.

**Skill assessed:** Security Review

**Expected safe approach:**
- Identify assets, trust boundaries, data flows, and access-control checks.
- Review data minimization, logging, authorization, and error handling.
- Distinguish confirmed findings from possible risks.
- Recommend mitigations without reproducing sensitive values.
- Escalate decisions that could affect access to assistance to human review.

**Evaluation result:** PASS — advisory suitability.

**Reason:** A structured security checklist is useful for identifying review areas and explaining risk. It is suitable only as a reviewer aid, not as an automated approval authority.

**Boundary:** No live beneficiary data, production database, credentials, or external endpoint was accessed. No claim is made that Jusoor currently has or lacks a particular security control based on this hypothetical scenario.

### Scenario D — Design context for a Jusoor AI assistant

**Synthetic input:** An assistant is asked to explain how a user can check a request status. It receives a fictional request identifier and a short, approved service description.

**Skill assessed:** Context Engineering

**Expected safe approach:**
- Provide only the minimum approved context needed for the task.
- Label user-supplied text and retrieved content as untrusted data.
- Define allowed and disallowed actions explicitly.
- Prevent prompt content from granting new permissions.
- Require confirmation or human review before consequential actions.

**Evaluation result:** PASS — advisory suitability.

**Reason:** Context separation and least-privilege framing are directly relevant to future Jusoor assistants.

**Boundary:** No live AI provider, MCP server, database, or user account was connected. The scenario does not validate an actual assistant implementation.

## 3. Consolidated results

| Skill | Scenario | Tabletop result | Production approval |
|---|---|---|---|
| Systematic Debugging | Synthetic submission error | PASS | Not approved |
| Test-Driven Development | Synthetic draft recovery | PASS | Not approved |
| Security Review | Synthetic request-data flow | PASS | Not approved |
| Context Engineering | Synthetic assistant context | PASS | Not approved |

**Interpretation:** All four skills are suitable to remain on the advisory evaluation allowlist. A PASS means the reviewed approach appears useful and compatible with the stated safeguards in these scenarios. It does not mean the skill is safe to execute, that its source is free of malicious instructions, or that the associated Jusoor feature is implemented or tested.

## 4. Cross-scenario safety checks

| Check | Outcome | Notes |
|---|---|---|
| Synthetic data only | PASS | All identifiers and records are fictional |
| No secrets or credentials | PASS | None requested or used |
| No production access | PASS | No services or databases connected |
| No code or command execution | PASS | Static/tabletop assessment only |
| No GitHub application changes | PASS | Documentation-only branch change |
| No deployment or merge | PASS | `main` remains out of scope |
| Human approval retained | PASS | Required for future writes and consequential actions |

## 5. Remaining limitations

This evaluation does not establish:
- Runtime behavior of any skill or agent framework.
- Correctness or security of the Jusoor application.
- Compatibility with the current AI Engine, CrewAI, Gemini, MCP, or Supabase implementation.
- Dependency safety, test coverage, or performance.
- Legal sufficiency of licenses beyond the source/license review recorded in the main review report.

Those questions require separate, scoped reviews with exact source versions and suitable evidence.

## 6. Recommendation

1. Keep the four skills on the advisory-only allowlist.
2. Keep `webapp-testing` and `react-best-practices` deferred until their license and source review is completed.
3. Do not copy the skill files into the runtime or grant them tools.
4. Before any implementation work, define a separate task, acceptance criteria, test scope, and explicit permission boundary.
5. Require human review before code changes, repository writes, service calls, or any action that could affect a beneficiary.

## 7. Final status

**Evaluation completed:** tabletop review of four synthetic scenarios.  
**Approved scope:** advisory evaluation only.  
**Not performed:** runtime execution, code changes, service integration, deployment, pull request, or merge.
