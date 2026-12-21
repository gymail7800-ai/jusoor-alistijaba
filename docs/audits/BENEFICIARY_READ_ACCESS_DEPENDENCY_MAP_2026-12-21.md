# Beneficiary read-access dependency map — 2026-12-21

## Scope
Read-only source inspection of the current main branch after PR #108. This document maps UI dependencies that must be preserved before removing browser access to beneficiary_pii. It does not change application behavior, database policies, schema, secrets, or deployments.

## Verified browser dependencies

### 1. Shared cloud loader — assets/js/sync.js: loadBenCloud()
The loader currently selects all columns from public.beneficiaries (up to 500), selects all columns from public.beneficiary_pii (up to 500), joins the results in browser memory using beneficiary_ref, populates benState.list and benState.piiMap, then invokes public ticker, registry, and admin renderers. This is the central cutover point. Removing only the PII query will leave staff screens without required fields; keeping it preserves the existing exposure.

### 2. Registry and map — assets/app.js: renderRegistryView()
The registry uses head_name for fuzzy search and display, plus beneficiary reference, governorate, district, camp, housing, priority, and household counts. The map aggregates counts by governorate. A replacement must return only fields required by the authenticated staff role and must not return phone numbers to the general registry.

### 3. Admin review — assets/app.js: renderAdminViews()
The review queue displays name and case location, then calls reviewBeneficiaryCase(). That write currently targets legacy columns review_status and beneficiary_ref, which do not match the inspected production schema (status, UUID id, and ref_code). A secure read endpoint alone will not fix this write path. Review actions need a separate authenticated, role-checked server operation and an explicit lifecycle mapping.

### 4. WhatsApp coordination — assets/app.js: renderAdminViews()
The staff panel displays head_name and whatsapp_number and creates WhatsApp links. This is high-sensitivity access. It must be a separate staff-only response, gated by a verified Supabase user and active app_users membership with an explicitly approved role and organization scope. Do not include phone numbers in the general registry response or public API.

### 5. Export — assets/app.js: exportDisplacedExcel()
The export currently derives rows from the shared benState.list, including beneficiary name and location. The replacement must be an explicit staff export operation with authorization and an auditable scope; it must not silently become available to every visitor when the shared list is loaded.

### 6. Public display ticker
renderDisplacedTicker() only displays public_display_name when public_display_consent === true. The inspected production schema does not contain those two fields. Do not infer public-display consent from general registration consent or expose names until a separate, verified consent model exists.

## Required target separation

| Data path | Permitted data | Required boundary |
|---|---|---|
| Public landing / ticker | Aggregate counts and explicitly consented display names only | No PII table access; fail closed when consent evidence is absent |
| Staff registry / map | Minimum case fields needed for assigned operational work | Verified JWT, active staff membership, organization/assignment scope |
| Staff review queue | Minimum identity and case fields needed for human review | Separate authenticated endpoint and authorized review role |
| WhatsApp coordination | Phone/WhatsApp and name only when operationally necessary | Explicit role permission, organization scope, no public response |
| Export | Approved fields for approved scope | Server-side authorization, bounded export, audit event |
| Registration receipt | Server-generated reference and generic confirmation | No PII echo or privileged table reads |

## Cutover gates
1. Define the authoritative membership rule using the actual app_users schema, including duplicate/missing membership behavior and organization scoping.
2. Implement and test staff read endpoints against synthetic data in development. Do not use a service-role key in the browser.
3. Replace each consumer above with the correct endpoint; do not route all staff capabilities through one broad endpoint.
4. Add HTTP tests for anonymous denial, inactive-user denial, wrong-role denial, cross-organization denial, allowed staff access, and response-field minimization.
5. Verify the public site and staff screens with synthetic fixtures before changing production grants or policies.
6. Only after all consumers have migrated, remove browser access to beneficiary_pii and revoke obsolete grants in a separately reviewed production change.

## Important blockers
- The existing frontend review update uses legacy fields and identifiers that do not exist in the inspected production beneficiary schema.
- Production status defaults to active; no review_status column was observed. This document does not invent a pending/approved lifecycle.
- Production schema has UUID beneficiaries.id and beneficiary_pii.beneficiary_id; the current frontend joins on beneficiary_ref, which is not the production relationship.
- Public-display consent fields were not observed in the inspected production schema.
- This repository audit does not prove the live RLS policy state has changed. No production data rows were read.

## Verification
- Source files inspected: assets/js/sync.js, assets/app.js, and index.html.
- GitHub code search confirmed the PII table read is in loadBenCloud() and identified consumers of head_name, whatsapp_number, and benState.list.
- No runtime code, tests, Supabase schema, RLS policies, functions, production data, or deployments were modified.
