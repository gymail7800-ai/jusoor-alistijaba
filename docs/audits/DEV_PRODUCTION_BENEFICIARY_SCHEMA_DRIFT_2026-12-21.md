# Dev / Production Beneficiary Schema Drift — 2026-12-21

## Purpose

Record the verified difference between the production registration tables and the isolated development fixture before any public registration endpoint is implemented.

## Safety boundary

- Production inspection was limited to information_schema and PostgreSQL constraint metadata.
- Development inspection was limited to metadata and policy definitions.
- No beneficiary or PII rows were selected.
- No schema, policy, grant, secret, function, or deployment was changed in either project.

## Production schema (public)

The current production `public.beneficiaries` and `public.beneficiary_pii` tables include the following relevant properties:

- `beneficiaries.id`: UUID primary key with `gen_random_uuid()` default.
- `beneficiaries.ref_code`: required and unique.
- `beneficiaries.gov` and `district`: required text fields.
- Family counts, housing, priority, `status`, duplicate metadata, `registered_by`, and timestamps are present.
- `beneficiary_pii.beneficiary_id`: required UUID, unique, FK to `beneficiaries.id` with cascade delete.
- `beneficiary_pii.head_name`: required.
- Consent and contact fields live in `beneficiary_pii`.

Production's default `beneficiaries.status` is `active`; no `review_status` column exists.

## Development fixture (jusoor_security_test)

The isolated fixture has:
- `beneficiaries.id`, `ref_code`, `organization_id`, `gov`, `district`, `camp`, `family_size`, `status`, `duplicate_flag`, `created_at`.
- `beneficiary_pii.id`, `beneficiary_id`, `head_name`, `phone`, `national_id_hash`, `consent_given`, `whatsapp_number`, `whatsapp_consent`, `created_at`.
- Unique `ref_code`, primary keys, unique PII `beneficiary_id`, and cascade FK.
- `family_size > 0` check.
- `status` defaults to `pending` in the fixture, unlike production's `active`.
- Organization scoping exists only in the development fixture.

The fixture omits several production fields, including `males_count`, `females_count`, `children_under5`, `housing_type`, `priority_level`, `vulnerability_tag`, `duplicate_of`, `review_note`, and `registered_by`.

## Why this blocks endpoint implementation

The existing synthetic fixture proves a limited RLS boundary and an isolated transaction/idempotency harness. It does not prove compatibility with production's full table contract.

In particular:
1. A test passing against the fixture can still fail against production due to omitted columns or different defaults.
2. The fixture's `pending` status default cannot be treated as evidence that production supports the same lifecycle.
3. Organization membership is a development-only addition and must not be assumed to exist in the production public registration path.
4. The public endpoint needs a narrowly scoped server-side write path; the fixture's staff-read policies do not authorize public submission.
5. The current browser code still writes directly to the two tables and uses mismatched fields; it must not be considered migrated.

## Required next engineering step

Create a dedicated synthetic integration schema or project fixture that mirrors the production registration columns, types, defaults, constraints, and foreign keys exactly, while keeping synthetic organization and test identity data isolated. Then test:
- valid and invalid payload mapping;
- required `gov`, `district`, `head_name`, and consent handling;
- generated `ref_code` and UUID linkage;
- atomic beneficiary + PII insert/rollback;
- concurrent idempotent replay;
- explicit pending-review lifecycle once approved;
- no public SELECT access to PII;
- staff-only review authorization separately from public submission.

Do not modify the existing RLS fixture in place: it serves a different test purpose. Do not apply this fixture to production.

## Verification

Metadata comparison was performed against production project `jusoor` and development project `jusoor-dev`. No user records were read. This document is an audit result, not an integration-test pass.
