# Jusoor Humanitarian Response — Synthetic MVP

## Scope

This is a design and API prototype for a humanitarian workflow covering:
1. Remote preliminary intake (represented only by fixed fictional fixtures in this phase).
2. Case management and status tracking.
3. Needs assessment with verification status.
4. Referral drafting and tracking.
5. Assistance proposal and delivery tracking.
6. A minimal audit-event view.

## Safety boundary in this phase

- The demo contains only two fictional, pre-seeded cases. It does not accept intake submissions or arbitrary personal fields.
- No database, file storage, document upload, geolocation, messaging, referral dispatch, or aid distribution is connected.
- The API is bearer-token protected and is available only when the AI Engine is explicitly enabled in `mock` mode.
- Case records, referrals, and assistance items are returned as read-only fixtures. No writes or persistence occur.
- Need levels are unverified indicators, not eligibility scores or allocation decisions.
- A referral is only a draft; it is not sent. Assistance is only proposed; it is not delivered.
- Every consequential decision requires an authorized human reviewer. AI must never autonomously approve, reject, rank, or deprioritize a household.

## API

- `GET /v1/humanitarian/demo/overview` — synthetic dashboard summary, cases, and demo audit events.
- `GET /v1/humanitarian/demo/cases/{case_id}` — lookup of a fixed synthetic case ID only.

Both routes require `Authorization: Bearer <private-token>`, `AI_ENGINE_ENABLED=true`, and `AI_ENGINE_MODE=mock`. The deployment defaults remain disabled.

## Workflow model for later phases

`Pre-registration → Human verification → Needs assessment → Human case review → Referral draft → Authorized referral → Assistance follow-up → Case closure review`

Each transition should eventually record actor, timestamp, reason, previous/new status, and approval reference. No transition to authorized referral, approved assistance, or case closure should be automated.

## Before real-person pilot

Do not enable real intake until all of the following are completed and independently reviewed:
- A data-protection impact assessment and documented purpose/legal basis.
- Data minimization, plain-language informed consent, withdrawal and correction procedures.
- Threat model, encryption in transit/at rest, retention/deletion schedule, backup controls, and breach response.
- Role-based access, least privilege, organization/tenant isolation, audit integrity, and tested authorization.
- Safe document handling and malware scanning if uploads are later introduced.
- Humanitarian safeguarding, referral partner agreements, service-directory verification, complaints/appeals, and offline alternatives.
- Clear disclosure that Jusoor preliminary registration is not official displacement status and does not guarantee aid.

Never use real names, phone numbers, exact addresses, identity documents, health narratives, or precise household locations in development fixtures, screenshots, or tests.

## Arabic dashboard preview

Open `humanitarian-demo.html` from the repository preview. The existing V3 landing page links to it. The responsive Arabic RTL dashboard provides:
- Search/filter for the two fixed synthetic cases.
- Read-only case detail cards and household-level synthetic summaries.
- Needs, referral-draft, and proposed-assistance tables.
- An in-memory workflow walkthrough from preliminary registration through closure review.
- No intake form, arbitrary data entry, browser storage, API calls, database writes, outbound messages, referral dispatch, or assistance delivery.

The workflow walkthrough changes only the page's temporary JavaScript state and resets on refresh. This page is a UI demonstration, not an operational case-management system.


## Next-phase governance policy (design-only)

The AI Engine package now contains a pure, testable access-policy specification:
- `case_worker`: prepares preliminary records, needs assessments, referral drafts, and assistance proposals.
- `reviewer`: verifies and reviews cases, referrals, and assistance proposals; cannot dispatch or deliver.
- `supervisor`: currently has the same bounded review permissions; no implicit user-administration power.
- `auditor`: can inspect audit metadata only, not case contents.

The policy explicitly denies referral sending, eligibility approval/rejection, aid delivery, case closure, and user administration to all four roles. This is a policy model only; it is not yet authentication, tenant isolation, or server-side authorization.

An immutable, process-local audit-chain demonstration records synthetic actor IDs, role, action, synthetic case ID, reason code, timestamp, and a SHA-256 link to the preceding event. It is not durable, independently tamper-proof, or suitable as a production audit store. No route uses it and no data is persisted.

Before connecting this policy to real users, implement verified identity claims, organization/tenant scoping, database-enforced authorization, independent security review, and durable audit retention. Keep referral dispatch and assistance delivery disabled until separate partner authorization and human approval workflows are implemented and audited.


## Security review
See [SECURITY_THREAT_MODEL.md](./SECURITY_THREAT_MODEL.md) for the prototype trust boundaries, STRIDE threats, authorization requirements, data-protection gates, and no-go criteria for real-person data. The current decision remains synthetic-only; client-side roles and the in-memory audit demonstration are not production security controls.
