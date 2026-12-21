# Beneficiary Registration Schema Mapping Audit — 2026-12-21

## Scope and safety

Read-only comparison of the current `assets/app.js` registration path against production PostgreSQL metadata for `public.beneficiaries` and `public.beneficiary_pii`.

No beneficiary rows or PII values were queried. No production schema, policy, grant, function, secret, or deployment was changed.

## Verified production schema

### `public.beneficiaries`

Columns relevant to registration:
- `id uuid primary key default gen_random_uuid()`
- `ref_code text NOT NULL UNIQUE`
- `gov text NOT NULL`
- `district text NOT NULL`
- `camp text NULL`
- `family_size integer NOT NULL DEFAULT 1`
- `males_count integer NOT NULL DEFAULT 0`
- `females_count integer NOT NULL DEFAULT 0`
- `children_under5 integer NOT NULL DEFAULT 0`
- `housing_type text NULL DEFAULT 'خيمة'`
- `priority_level text NULL DEFAULT 'متوسطة'`
- `status text NOT NULL DEFAULT 'active'`
- `duplicate_flag boolean NOT NULL DEFAULT false`
- `duplicate_of uuid NULL`
- `review_note text NULL`
- `registered_by text NULL`
- `created_at timestamptz NOT NULL DEFAULT now()`

Other columns include `vulnerability_tag`. No production columns named `beneficiary_ref`, `governorate`, `review_status`, `similarity_reason`, `informed_consent`, `created_by`, or `public_display_consent` / `public_display_name` were present in the verified table metadata.

### `public.beneficiary_pii`

- `id uuid primary key default gen_random_uuid()`
- `beneficiary_id uuid NOT NULL UNIQUE`, FK to `beneficiaries.id` with ON DELETE CASCADE
- `head_name text NOT NULL`
- `phone text NULL`
- `national_id_hash text NULL`
- `consent_given boolean NOT NULL DEFAULT false`
- `whatsapp_number text NULL`
- `whatsapp_consent boolean NOT NULL DEFAULT true`
- `created_at timestamptz NOT NULL DEFAULT now()`

There is no `beneficiary_ref` or `camp` column in this table. No triggers were returned for either registration table in the inspected metadata.

## Frontend-to-database mapping

| Current frontend field | Current destination | Production-compatible mapping | Decision |
|---|---|---|---|
| `beneficiary_ref` | beneficiaries + beneficiary_pii | Generate unique `beneficiaries.ref_code`; use returned `beneficiaries.id` as `beneficiary_pii.beneficiary_id` | Must be redesigned server-side |
| `governorate` | beneficiaries | `gov` | Safe semantic mapping, normalize and validate |
| `district` | beneficiaries | `district` | Validate required value |
| `camp` | beneficiaries and PII | `beneficiaries.camp` only | Remove from PII payload |
| `head_name` | PII payload | `beneficiary_pii.head_name` | Keep only server-side |
| `phone` / `whatsapp_number` | PII payload | Existing PII columns | Decide whether both represent the same number; do not duplicate without semantics |
| `whatsapp_consent` | PII payload | `beneficiary_pii.whatsapp_consent` | Preserve explicit checkbox value |
| `informed_consent` | beneficiaries | `beneficiary_pii.consent_given` | Consent is attached to PII record in current schema; confirm text/version and timestamp requirements |
| `males_count` | beneficiaries | `males_count` | Validate non-negative integer |
| `females_count` | beneficiaries | `females_count` | Validate non-negative integer |
| `children_under5` | beneficiaries | `children_under5` | Validate non-negative integer and define overlap with sex counts |
| `family_size` | beneficiaries | `family_size` | Current frontend sums male + female counts; confirm children are subsets and enforce consistency |
| `housing_type` | beneficiaries | `housing_type` | Validate against approved values |
| `priority_level` | beneficiaries | `priority_level` | Validate against approved values |
| `review_status` | beneficiaries | No matching column | Do not write; lifecycle must use approved `status` model |
| `similarity_reason` | beneficiaries | No matching column | Do not write; use a reviewed internal audit/review field if required |
| `created_by` | beneficiaries | No matching column; `registered_by` exists | Define trusted actor semantics; never trust a browser-supplied actor |
| `duplicate_flag` | beneficiaries | `duplicate_flag` | Only server-side similarity/review logic may set this |
| `public_display_consent` / `public_display_name` | public ticker reads these fields | No matching columns in the verified schema | Do not infer consent or display a name; separate explicit opt-in design is required |

## Critical lifecycle mismatch

The production `beneficiaries.status` column defaults to `active`. The current frontend expects `review_status` values such as `pending`, `approved`, and `suspended`.

It is unsafe to map `pending` to `active` or to assume that the existing `status` column supports the UI lifecycle. Before implementing registration, define the allowed status values and whether new public submissions should be stored as `pending`, `active`, or another explicit state. If the current schema cannot represent the intended review lifecycle, propose a migration only after the state machine is approved and tested in dev.

## Security findings relevant to the endpoint

The inspected production RLS policies currently allow:
- `anon` and `authenticated` INSERT and SELECT on `beneficiaries` with unconditional predicates.
- `anon` and `authenticated` INSERT on `beneficiary_pii` with unconditional checks.
- `authenticated` SELECT and UPDATE on `beneficiary_pii` with unconditional predicates.

These policies make a direct browser-to-table registration and PII-read design unacceptable. The replacement must remove public direct access only as part of a coordinated migration after the frontend is migrated and verified. Do not revoke policies or grants in this audit step.

## Required implementation design

1. Browser submits one bounded payload to a dedicated Edge Function, not to either table.
2. Edge Function validates origin, request shape, CAPTCHA proof, and server-side abuse controls.
3. Edge Function invokes one narrowly scoped transactional database operation.
4. The database operation creates the beneficiary, obtains its UUID and unique `ref_code`, then inserts exactly one linked PII row using `beneficiary_id`.
5. Idempotency is durable and bound to the transaction; concurrent replay cannot create a second pair.
6. Response contains only the tracking reference and a generic received state.
7. No public API returns PII or internal UUIDs.
8. Staff review uses a separate authenticated path with active organization membership checks.

## Open decisions blocking implementation

- Canonical initial beneficiary status and allowed transitions.
- Whether `family_size` includes all children and how count fields relate.
- Exact consent statement/version, timestamp, and WhatsApp opt-in semantics.
- Approved values for governorate, district, housing type, and priority.
- Trusted source for `registered_by`.
- Public-display opt-in schema and whether a separate public projection is required.
- Durable rate-limit identity and CAPTCHA provider/configuration in dev.

## Verification boundary

This is a metadata and source-code audit only. It is not an end-to-end test and does not establish that the current public registration path is safe or operational. Keep public registration changes disabled until the open decisions and HTTP tests are complete.
