# Jusoor AI Engine (Phase 1)

An isolated Python service that introduces a CrewAI-backed multi-agent layer without embedding the framework in the V3 browser application.

## Agent roles

- **Operations** — workflow analysis and operational improvement proposals.
- **Data** — quality analysis of explicitly supplied, non-sensitive aggregates.
- **Response** — drafts beneficiary-response workflows; no outreach.
- **Oversight** — risk, access-control, fairness, and policy review.
- **Reporting** — executive summaries from supplied context.

## Safety posture

- Disabled by default: `AI_ENGINE_ENABLED=false`.
- Mock mode by default: `AI_ENGINE_MODE=mock`.
- Task API requires a privately configured bearer token.
- No Supabase client, database credentials, service-role key, browser, messaging, or write-capable tools are provided to agents.
- Agent output is advisory and always requires human approval.
- Task context is untrusted input; PII is redacted before it reaches a model adapter.
- `/health` is read-only. No production deployment or Supabase changes are included.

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

## Optional CrewAI and Gemini adapter

Install `pip install -e ".[crewai]"` only in an approved runtime. Configure `AI_ENGINE_ENABLED=true`, `AI_ENGINE_MODE=crewai`, `AI_ENGINE_API_TOKEN`, `LLM_MODEL`, and `LLM_API_KEY` through a private secret manager/environment—not Git. For Gemini, use a CrewAI model identifier in the form `gemini/<approved-model-id>`. The adapter explicitly constructs a CrewAI `LLM` and passes it to every agent; it does not rely on CrewAI's default model. Provider usage may incur charges. Do not enable this until the provider, exact model, runtime, and budget are explicitly approved.

CrewAI is imported lazily and receives no tools. The `multi_agent` role coordinates five sequential specialists (operations, data, response, oversight, reporting). Each stage receives the previous stage's findings; the crew has no database, browser, messaging, or write tools. This is an analysis-only workflow, not autonomous execution. Supabase access through a server-side policy gateway, durable audit trails, queues, and deployment remain separately gated phases.

## API

- `GET /health` — safe service status.
- `POST /v1/tasks` — advisory task; requires `Authorization: Bearer <private-token>`. Use `role: "multi_agent"` to run the five-stage CrewAI workflow.

Example request body:

```json
{
  "role": "oversight",
  "objective": "Review the proposed access-control matrix",
  "context": {"scope": "high-level policy only"}
}
```

## Phase boundaries

This is a scaffold and testable adapter, not a deployed service and not yet connected to Jusoor V3 or Supabase. No PR is opened or merged by this change.
