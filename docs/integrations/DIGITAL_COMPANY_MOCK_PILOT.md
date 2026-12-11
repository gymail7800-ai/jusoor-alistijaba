# Digital Company Mock Pilot

## Purpose

The first Jusoor digital-company pilot is a deterministic planner. It demonstrates how a coordinator can divide a request among six specialist departments without invoking a language model or external automation platform.

## Departments

1. Operations Manager — decomposes the objective into tasks, dependencies, and priorities.
2. Intake Classifier — classifies the work and identifies missing information without collecting personal data.
3. Research Analyst — identifies public research questions and sources that require verification.
4. Documentation Specialist — proposes SOPs and documentation deliverables.
5. Communications Drafter — drafts internal-only communications; it cannot send messages.
6. QA & Compliance — reviews completeness, privacy, permissions, risks, and human approval needs.

The QA & Compliance department is the final quality gate.

## API

`POST /v1/company/plan`

Request example:

```json
{
  "objective": "Prepare a safe synthetic pilot for a digital response team",
  "work_type": "operations"
}
```

Allowed work types: `operations`, `research`, `intake`, `reporting`.

The route uses the same private bearer token and engine-enabled gate as the advisory task API. It additionally rejects non-mock mode. The deployment default remains disabled.

## Explicit non-capabilities

- No LLM inference or CrewAI execution.
- No n8n instance, workflow import, or workflow activation.
- No Supabase/database access or persistence.
- No email, WhatsApp, Telegram, or other outbound communication.
- No record mutation, file changes, deployment, or external API calls.
- No autonomous approval or consequential decision.

Every assignment is returned as `planned`; all write, contact, and external-service capability flags are false. Human approval remains required.

## Local test

From `services/ai-engine`:

```bash
python -m pip install -e ".[test]"
python -m pytest -q tests/test_digital_company.py
```

Use a synthetic API token in local tests only. Never commit a real token or configure one in a public/browser environment.
