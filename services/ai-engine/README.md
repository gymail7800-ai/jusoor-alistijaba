# Jusoor AI Engine (Phase 1)

An isolated Python service that introduces a multi-agent analysis layer without embedding orchestration in the V3 browser application.

## Safety posture
- Disabled by default: `AI_ENGINE_ENABLED=false`.
- Mock mode by default: `AI_ENGINE_MODE=mock`.
- Agent output is advisory and requires human approval.
- Queue ingress is disabled by default and accepts only strict synthetic task envelopes.
- The worker is a separate opt-in process; no worker is started by the FastAPI app.
- No beneficiary PII, database credentials, service-role key, browser, messaging, or write-capable tools are exposed to agents.
- No live provider, Telegram, donor/beneficiary message, or external side effect is enabled by this queue worker.

## Local development

```bash
cd services/ai-engine
python -m venv .venv
. .venv/bin/activate
pip install -e ".[test]"
pytest
uvicorn jusoor_ai_engine.main:app --host 127.0.0.1 --port 8090
```

## Queue runtime

- `POST /v1/internal/ai-tasks` — private bearer-token endpoint, disabled until its flag, token, and dedicated producer DSN are configured.
- `python -m jusoor_ai_engine.queue_worker` — separate worker process, disabled until its flag and dedicated worker DSN are configured.
- Only synthetic `SYN-` references and six department codes are accepted.
- Database connections assume separate NOLOGIN producer/worker roles with RLS; generic `service_role` is not used.
- See `docs/AI_QUEUE_SERVER_CONNECTION.md` for the activation boundary.

## Optional CrewAI adapter

CrewAI remains optional and disabled. Provider usage may incur charges and requires separate explicit approval. No provider calls are performed by the queue worker in this phase.
