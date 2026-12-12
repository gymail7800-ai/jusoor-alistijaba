# ByteChef Mock POC — Jusoor AI

**Status:** Local contract prototype only  
**Branch:** `feat/bytechef-mock-poc`  
**Base:** `jusoor-v3-development`

## Purpose

Prove that Jusoor can define a small, typed workflow request/result boundary for a future ByteChef workflow without starting ByteChef or connecting any external system.

## Implemented

- `services/ai-engine/jusoor_ai_engine/bytechef_mock.py` defines strict Pydantic request/result models and a deterministic mock workflow.
- `services/ai-engine/tests/test_bytechef_mock.py` checks routing, validation, deterministic output, and safety invariants.
- Requests accept only synthetic references beginning with `SYN-`; arbitrary extra fields are rejected.
- The result is always `awaiting_human_review`; it explicitly states that no outbound calls, database writes, or beneficiary decisions occurred.

## Deliberate limits

This is **not** a ByteChef runtime integration. It does not call ByteChef, create workflows, expose an API endpoint, connect to Supabase, use CrewAI, send Telegram messages, invoke an LLM, or access Render. No secrets or provider credentials are required.

The mock uses controlled category/urgency enums rather than free-text case narratives, reducing the risk of accidental personal or beneficiary data entering test fixtures. The `idempotency_key` is validated as a contract field but is not persisted or used to trigger execution.

## Verification

Run from `services/ai-engine`:

```bash
python -m pip install -e ".[test]"
python -m pytest -q tests/test_bytechef_mock.py
```

The existing AI Engine workflow installs the same test extra and runs the full `tests/` suite on pushes/PRs targeting the development branch.

## Next gate

Before a real ByteChef instance is considered, review the contract and threat model, then separately approve any infrastructure. A future gateway adapter must authenticate the Jusoor actor and organization on every request, enforce allowlisted operations server-side, persist approvals in Jusoor, and include replay/idempotency and timeout controls. ByteChef must not become the authorization authority or connect directly to Supabase.
