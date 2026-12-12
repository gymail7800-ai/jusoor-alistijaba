# Human Approval API — Jusoor V3

**Status:** development-only, unmounted API contract. This router is not included in the live application and does not make approvals operational in production.

## Routes

The factory `create_approval_router(...)` in `jusoor_ai_engine.approval_api` exposes three routes when a host deliberately mounts it:

- `POST /internal/approvals` — request approval for an allowlisted action and exact message intent.
- `POST /internal/approvals/{approval_ref}/approve` — approve a pending request.
- `POST /internal/approvals/{approval_ref}/reject` — reject a pending request.

The request endpoint returns only the approval reference, state, and expiry. It never returns the message text, HMAC digest, requester details, or approver details.

## Trust boundaries

1. Every route requires a bearer token verified by the injected Supabase JWT verifier.
2. The subject is read only from verified claims. A client cannot submit a subject, role, active-membership flag, or approval-verification flag.
3. The organization reference is only a selector. The API resolves the caller's membership from the injected server-side repository and requires exactly one active membership for that subject and organization.
4. The role is copied from that server-side membership into `ApprovalActor`. The approval service and PostgreSQL repository re-check action capability, approver role, organization scope, requester/approver separation, request expiry, and one-time consumption.
5. Request models reject unknown fields. Actions use the existing `Action` literal allowlist. Message text is bounded to 1,000 characters and is bound by the approval service's HMAC digest.
6. Approval decisions use a non-disclosing 404 for missing, expired, cross-organization, self-approval, or ineligible requests. Backend errors return generic 503 responses.

## Host integration requirements — not implemented here

- Keep this router unmounted until a reviewed host composition supplies the real JWT verifier, membership repository, persistent approval service, and secret-manager-backed HMAC digest.
- Ensure the membership adapter returns fresh records from the trusted database, not JWT user metadata or client state.
- Provision and rotate the approval HMAC key through a secret manager; define invalidation/re-key behavior for outstanding requests.
- Apply request rate limits and audit/monitor operational errors without logging bearer tokens, message text, HMAC material, or personal data.
- Add idempotency and operation-outcome reconciliation before connecting approval consumption to any external or consequential dispatcher.
- Mount only behind the internal gateway and verify the complete request-to-database path in an isolated Supabase project before any production review.

## Verification

The API tests use fake verifiers, synthetic membership records, and a fake service. They cover missing/malformed/invalid bearer tokens, inactive/ambiguous/wrong-organization membership, membership backend failure, action-role denial, strict request models, server-derived roles, approve/reject routes, self-approval and ineligible-approver denial propagation, expired/consumed/replayed decision denial, response-state mismatch, and non-disclosing failures. Persistent state transitions, self-approval, expiry, one-time consumption, and concurrency are separately tested by the ephemeral PostgreSQL repository suite. These are contract and synthetic database tests, not live Supabase Auth or production database integration tests.

## Explicit non-actions

No router mounting, live Supabase SQL/Auth change, secrets access or mutation, beneficiary-data access, LangBot deployment, CrewAI dispatch, production branch change, merge, or deployment was performed.
