# Isolated beneficiary RLS fixture — verification

Environment: jusoor-dev (mvwngbgdjwwhfobfiudl)  
Migration: 20261221122034_create_isolated_beneficiary_rls_test_fixture  
Schema: jusoor_security_test  
Data: synthetic only; no production records or PII copied.

## What was created

A dedicated, non-Data-API schema with three minimal tables matching the inspected beneficiary identity shape:
- app_users: synthetic user-to-organization membership and active status.
- beneficiaries: synthetic non-PII beneficiary rows scoped to organizations.
- beneficiary_pii: synthetic PII rows linked to beneficiary IDs.

RLS is enabled on all three tables. Authenticated reads are scoped to an active staff membership in the same organization. Pending or inactive representatives receive no beneficiary or PII rows. Client write privileges were not granted. Anonymous users have no schema usage.

## Executed checks

| Test identity | Expected | Observed |
|---|---:|---:|
| Active representative, organization A — beneficiaries | 1 | 1 |
| Active representative, organization B — beneficiaries | 1 | 1 |
| Pending representative — beneficiaries | 0 | 0 |
| Active representative, organization A — PII | 1 | 1 |
| Pending representative — PII | 0 | 0 |
| Anonymous role attempting schema access | denied | denied (permission denied for schema) |

Catalog inspection confirmed RLS is enabled on all three fixture tables and authenticated has SELECT only. No INSERT, UPDATE, or DELETE grant was added for authenticated. The schema is not exposed through the Data API.

## Scope and limitations

This fixture proves a basic organization-scoped read policy pattern in the development project only. It is not a production migration and is not a complete replacement for the live schema. It does not yet test:
- actual Supabase Auth users or browser JWT sessions;
- reviewer/admin distinctions beyond the shared staff allow-list;
- public server-mediated registration;
- rate limiting, idempotency, CAPTCHA/Turnstile, or similarity matching;
- offline sync, legacy clients, triggers, or full production constraints.

Do not apply this fixture to production. Next step is to extend synthetic integration tests and reconcile the real production column and client contracts before preparing a separate production migration.
