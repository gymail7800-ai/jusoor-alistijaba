# Public Beneficiary Registration API Contract Gate — 2026-12-21

## Status

Design and verification gate only. This document does not implement, deploy, or enable public registration. No production database or Edge Function is changed.

## Why this gate exists

The current browser registration and sync path does not match the production schema:
- The browser uses `beneficiary_ref`; production uses `beneficiaries.id` and `beneficiaries.ref_code`.
- `beneficiary_pii.beneficiary_id` references `beneficiaries.id`.
- Current UI code refers to review fields that do not exist in the production schema (including `review_status` and `similarity_reason`).
- The browser currently performs separate writes and has a PII-bearing sync/read path.

The dev-only transaction harness proves atomic insert, idempotent replay, and a simple rate bucket in a private synthetic schema. It is not an HTTP endpoint and its caller-supplied rate key is not a trustworthy public identity.

## Required public API contract

Endpoint name: `beneficiary-registration`

Method: `POST`

Request:
- `Content-Type: application/json`
- `Idempotency-Key`: required, 16–128 characters, high-entropy client-generated value.
- CAPTCHA proof: required; verification must occur server-side against a configured secret. The secret must never be committed, returned to the browser, or sent through chat.
- Bounded JSON body with an explicit allowlist of registration fields only.
- Reject unknown fields, oversized bodies, malformed values, unsupported origins, and missing/invalid CAPTCHA proofs.

Success response:
- HTTP 201 for a new submission; HTTP 200 for an idempotent replay.
- Return only `{ "tracking_reference": "...", "status": "received" }`.
- Never return names, phone numbers, national identifiers, matched beneficiary references, internal UUIDs, or database error details.

Failure response:
- Stable generic error codes only (for example `invalid_request`, `verification_required`, `temporarily_unavailable`).
- No PII in response bodies, logs, traces, or exception messages.
- Fail closed when CAPTCHA verification, rate limiting, or database persistence is unavailable.

## Trust and abuse controls

1. Use a strict origin allowlist for the deployed Jusoor site. CORS is not authentication; enforce request validation independently.
2. Verify CAPTCHA server-side and validate provider hostname, action, timestamp/age, and success fields. Keep the provider secret in Edge Function secrets only.
3. Do not accept a rate-limit identity from a JSON field or arbitrary client header.
4. Apply durable server-side abuse controls. Any client network identity must come from a platform-documented, gateway-controlled source; do not trust an unvalidated `X-Forwarded-For` value.
5. Keep idempotency durable and transactionally bound to the database write. A replay must return the original non-sensitive tracking reference without a second insert.
6. Keep the service credential server-side only. Do not expose service-role/secret keys in static GitHub Pages assets.
7. Separate public submission from staff review. Staff operations require a verified user JWT and an active organization membership/role check.
8. Do not use the existing `beneficiary-similarity` staff function as the public registration authorization path.

## Database contract must be finalized before implementation

The production schema metadata confirms:
- `beneficiaries.id` is the canonical primary key.
- `beneficiaries.ref_code` is the human-facing reference field.
- `beneficiary_pii.beneficiary_id` is the foreign key to `beneficiaries.id`.

Before writing the production-compatible RPC or migration, explicitly map every accepted form field to an existing column and confirm:
- Required/nullable constraints and database defaults.
- The canonical initial `status` value and allowed lifecycle transitions.
- Consent semantics and whether WhatsApp contact is independently consented.
- Reference generation and uniqueness constraints.
- Whether any triggers or constraints require additional fields.
- The staff review queue's canonical status and audit fields.

Do not silently translate `review_status` to `status`, or `beneficiary_ref` to `ref_code`, without a reviewed lifecycle contract.

## Required test matrix before any production proposal

### Request validation
- OPTIONS preflight and allowed-origin behavior.
- Reject disallowed origins, unsupported methods, missing content type, malformed JSON, unknown keys, and oversized bodies.
- Reject absent, expired, invalid, wrong-hostname, and wrong-action CAPTCHA proofs.
- Confirm secrets and PII are absent from logs and all error responses.

### Persistence and replay
- Valid synthetic submission creates exactly one beneficiary and one linked PII row.
- Same idempotency key returns the same tracking reference and creates no additional rows.
- Concurrent requests with the same key produce one logical submission.
- Failure during PII insert rolls back the beneficiary insert.
- Database outage fails closed and returns no internal details.

### Abuse and authorization
- Durable rate limits behave consistently across separate function instances.
- Client-supplied rate identity fields and spoofed forwarding headers cannot bypass controls.
- Public callers cannot read beneficiary or PII tables or invoke staff review operations.
- Staff review requires a valid JWT plus active membership in the correct organization.
- A representative in another organization cannot access the submission.

### Client and operations
- Registration and offline retry preserve the same idempotency key for the same logical submission.
- UI displays only the tracking reference and a truthful pending/review state.
- No browser query selects PII rows.
- Verify mobile browser behavior, network retries, and accessible error states.

## Release gates

- [ ] Production field/lifecycle mapping approved and documented.
- [ ] Dev schema mirrors relevant production constraints without real beneficiary data.
- [ ] CAPTCHA provider configured in dev secrets; no secret committed.
- [ ] Dedicated Edge Function implemented and tested over HTTP in dev.
- [ ] Durable rate limiting and concurrency tests pass.
- [ ] Browser registration and sync no longer read PII directly.
- [ ] Staff authorization tests pass.
- [ ] Security review and explicit production migration plan completed.

Until all gates pass, keep the endpoint undeployed or disabled and leave production unchanged.
