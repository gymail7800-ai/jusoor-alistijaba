# Beneficiary Registration Contract Audit — 2026-12-21

## Scope

Read-only comparison of the live frontend registration/sync code with the production Supabase table metadata, plus the isolated synthetic fixture in `jusoor-dev`.

No production rows or PII were queried. No production schema, policy, grant, function, secret, or Edge Function was changed.

## Verified findings

### 1. Frontend writes do not match the production relational schema

The current browser registration path in `assets/app.js` builds both `beneficiaries` and `beneficiary_pii` payloads with `beneficiary_ref`.

Production schema metadata shows:

- `public.beneficiaries` uses `id` (UUID primary key) and `ref_code` (unique text); it does not expose a `beneficiary_ref` column.
- `public.beneficiary_pii` uses `beneficiary_id` (UUID foreign key to `beneficiaries.id`); it does not expose a `beneficiary_ref` column.
- `beneficiary_pii` stores PII fields such as `head_name`, `phone`, `whatsapp_number`, and consent fields.

Therefore the current two-step inserts cannot satisfy the live schema contract as written. The code also does not use the generated beneficiary UUID to establish the PII foreign-key relationship.

### 2. Current browser sync assumes the same non-existent key

`assets/js/sync.js` selects both tables and joins records in the browser using `beneficiary_ref`. Production metadata instead defines the relation through `beneficiary_pii.beneficiary_id -> beneficiaries.id`.

The sync path also requests `select('*')` for both tables, which is incompatible with a least-privilege design for public/browser clients when PII is present.

### 3. Registration is not atomic

The current frontend sends two independent inserts. If the first succeeds and the second fails, the UI can end up with a partial beneficiary record. The offline path also enqueues two independent inserts, so retry ordering and duplicate submission behavior need a transaction/idempotency design.

### 4. Review and registry flows require a contract redesign

The current review action filters by `beneficiary_ref` and updates `review_status`. Production `beneficiaries` metadata instead includes `ref_code`, `status`, `duplicate_flag`, `duplicate_of`, and `review_note`; it does not include `review_status` or `similarity_reason`.

The current UI model and database model therefore need an explicit, tested mapping. Do not silently rename fields or infer status equivalence without defining the intended lifecycle.

### 5. Existing isolated RLS fixture is not an end-to-end contract fixture

The `jusoor_security_test` schema in `jusoor-dev` proves organization-scoped staff reads and anonymous schema denial using synthetic data. Its simplified columns (`ref_code`, `gov`, `status`, and UUID-linked PII) are useful for policy isolation, but it does not yet reproduce the full production schema or exercise the real registration API.

The fixture must remain development-only and must not be applied to production.

## Required implementation sequence

1. Define one canonical registration contract and an explicit mapping to production columns, including public status, review status, duplicate state, consent, and reference code.
2. Implement a server-side submission boundary in the development project only. It must validate input, generate the reference, write beneficiary and PII in one database transaction, and return only a non-sensitive tracking reference.
3. Add durable idempotency and rate limiting before accepting public traffic. A browser-only flag or random reference is not sufficient.
4. Keep PII inaccessible to anonymous/public clients. Staff reads must be constrained by active membership and organization; review writes must enforce reviewer/admin authorization server-side or through verified RLS.
5. Add synthetic integration tests for successful submit, validation failure, duplicate retry, partial-failure rollback, unauthorized review, cross-organization isolation, and offline retry reconciliation.
6. Only after those tests pass, prepare a separate production migration and rollout/rollback plan. Do not deploy or alter production policies as part of this audit.

## CI and PR status

The isolated fixture PR (#95) has successful GitHub Actions runs for the commit checked on 2026-12-21:
- Check HTML JS — success
- فحص الملفات — success
- Validate Jusoor AI Engine — success

PR #95 remains a draft and unmerged. CI success validates repository checks, not live Auth/API integration or production safety.

## Release gate

Do not enable the current browser registration/sync path against production until the schema mismatch, PII exposure, atomicity, authorization, idempotency, and rate-limit gaps are resolved and verified with synthetic integration tests.
