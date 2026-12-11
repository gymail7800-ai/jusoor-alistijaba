# Remote registration end-to-end workflow — safe preview

## User journey
1. Visitor opens the public information page and sees that the service is preliminary, not official registration, and not a promise of aid.
2. Before any personal-data collection in a future operational service, the person sees a plain-language privacy notice, purpose, responsible organization, retention period, correction/deletion route, complaints route, and safe alternatives.
3. The applicant completes only the minimum approved fields. Do not collect exact location, identity documents, biometrics, detailed protection narratives, or health information in the initial intake by default.
4. The server validates and rate-limits submission, issues a random unguessable tracking reference, stores a consent-version record, and returns a receipt only after successful durable commit. This server does not exist yet.
5. The applicant can check a non-sensitive status using an authenticated account or a secure verification channel. A reference alone must not reveal sensitive details.
6. A trained authorized intake worker reviews completeness; a separate reviewer verifies where required. Missing-information requests must use a safe, approved channel and must not disclose sensitive details.
7. Needs assessments, referrals, eligibility, assistance, and closure remain human decisions under approved partner mandates and separation of duties. No automated rejection or eligibility decision.
8. The applicant receives only a minimal status update. A grievance/appeal route and correction/deletion process remain available.

## Staff review preview
`remote-registration-staff-preview.html` contains two fully synthetic queue entries. Its buttons only change local in-memory demo text. It is not authentication, authorization, durable audit, or an operational work queue.

## Proposed lifecycle (server-side, not implemented)
- `draft` -> `submitted` -> `received` -> `under_review`
- `under_review` -> `needs_information` -> `under_review`
- `under_review` -> `review_completed` (review completion is not eligibility approval)
- Separate governed workflows for referral, eligibility, aid delivery, and closure. Do not encode them as automatic consequences of registration.

## Roles and controls
- Intake worker: see assigned minimum intake fields, record completeness, request missing information through approved workflow.
- Reviewer: verify/review with documented reason and separation of duties.
- Supervisor: resolve escalations and authorize only explicitly delegated actions.
- Auditor: metadata-only access by default; no case narratives.
- No shared "everyone is admin" role. Access must be individually authenticated, scoped to an organization and assignment, and least-privilege.
- Enforce authorization on the server and database, including object-level tenant checks and RLS. UI hiding is not security.

## Privacy, safety, and abuse controls
- Data protection impact assessment and safeguarding review before real intake.
- Purpose limitation, minimization, consent/versioning, retention and deletion schedule, correction, complaints and appeal.
- Encryption in transit and at rest, managed secrets, restricted staff access, immutable server-side audit, backups and incident response.
- Rate limits, abuse detection, duplicate handling with human review, CSRF protection, input validation, secure session handling, and safe notification design.
- No public searchable registry, public household names, precise location map, or reference-only disclosure of case details.
- Provide low-bandwidth and assisted/offline alternatives; do not make internet access a condition for aid.

## Implementation boundary
Current preview pages are static/browser-only and use synthetic fixtures. There is no live intake API, Auth integration, database persistence, staff login, or message dispatch. No real-person data should be entered. Supabase remains unchanged until a reviewed schema, RLS policies, authenticated first administrator onboarding, and server integration are explicitly approved.
