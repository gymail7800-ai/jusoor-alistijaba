# Humanitarian MVP Security Threat Model

**Status:** design review for a synthetic prototype only  
**Scope:** `humanitarian-demo.html`, the read-only synthetic API fixtures, and the design-only governance policy.  
**Out of scope:** production identity, real beneficiary data, live referrals, aid delivery, payment flows, partner integrations, and database persistence.

## Security decision

**No-go for real-person data or operational use.** The current browser dashboard is a demonstration, not a secure case-management system. Its workflow state is in memory; the broader V3 demonstration has client-side demo authentication and browser storage that can be altered by the user. Client-side role visibility is not authorization. The Python governance module is a policy specification only and is not wired to API endpoints or a trusted identity provider.

## Assets and trust boundaries

| Asset | Current prototype treatment | Required before a real pilot |
|---|---|---|
| Identity and contact details | Not collected by humanitarian dashboard | Data minimization, verified identity, lawful/appropriate basis, consent notice and safe alternatives |
| Case narrative and vulnerability | Synthetic fixtures only | Field-level access, encryption, strict purpose limitation, safeguarding review |
| Location | Fictional/coarse examples only | Avoid exact coordinates by default; restricted access and retention limits |
| Eligibility and prioritization | No automated decision | Documented human review, appeal/correction process, bias and harm assessment |
| Referral and assistance | Draft/proposal only | Partner agreement, explicit human approval, delivery verification and grievance channel |
| Audit history | In-memory hash-linked demonstration | Durable append-only store, independent access, protected backups and monitoring |
| Credentials and sessions | No real user identity in this prototype | Trusted identity provider, short-lived sessions, MFA for privileged roles, revocation |

## Threat analysis (STRIDE)

| Threat | Example | Required mitigation before live use |
|---|---|---|
| Spoofing | User changes localStorage role or impersonates a case worker | Server-verified identity; never trust browser role claims; secure session lifecycle |
| Tampering | Browser modifies case status, referral, or assistance record | Server-side state machine, database constraints, transaction authorization, immutable audit |
| Repudiation | User denies changing a case or approving a referral | Durable event log with actor, tenant, action, reason, timestamp and correlation ID |
| Information disclosure | Staff member sees cases outside assigned organization or purpose | Tenant-scoped queries, field-level authorization, least privilege, access review and monitoring |
| Denial of service | Automated requests overwhelm intake or expose case identifiers | Rate limits, abuse monitoring, safe error handling, backups and recovery plan |
| Elevation of privilege | Reviewer or client-side admin toggles access to dispatch assistance | Central authorization on every action; separation of duties; explicit approvals and independent checks |

## Required authorization model

1. Resolve the actor from a verified server-side session/token; do not accept role or organization IDs as authoritative request fields.
2. Bind every case to an organization/tenant and enforce tenant scoping in the data layer, not only in UI filters.
3. Authorize every read and write on the server, including object-level checks; deny by default.
4. Keep case-worker preparation separate from reviewer verification and supervisor approval.
5. Treat auditor access as metadata-only unless a separately approved, logged exception is defined.
6. Keep referral dispatch, eligibility decisions, assistance delivery, and case closure disabled until dedicated approval workflows and partner authority exist.
7. Require step-up authentication and dual control for privileged operations; log denied attempts without exposing sensitive payloads.

## Data protection and safeguarding gates

- Complete a Data Protection Impact Assessment (DPIA) and threat/risk assessment with relevant humanitarian protection expertise.
- Define purpose, lawful/appropriate basis, consent language, child-protection and safeguarding handling, correction/appeal routes, retention and deletion.
- Collect the minimum necessary data; do not collect biometrics or precise location by default.
- Encrypt data in transit and at rest; manage keys outside source control; test backup restoration and access revocation.
- Establish incident response, breach notification, staff training, partner due diligence, and a safe complaints/grievance channel.
- Conduct independent security testing, including authorization bypass, tenant isolation, IDOR, injection, XSS, CSRF, session theft, rate limits and audit integrity.
- Verify that hosting region, vendors, subprocessors, cross-border transfers and retention meet the agreed protection requirements.

## Release gates

A real-person pilot must not begin until all gates are evidenced and approved:

- [ ] DPIA and safeguarding review signed off.
- [ ] Partner mandate, roles, data-sharing agreement and referral authority documented.
- [ ] Verified identity, session security, MFA for privileged users and revocation tested.
- [ ] Tenant isolation and object-level authorization tested independently.
- [ ] Durable audit log, tamper detection, retention and access review implemented.
- [ ] Human review, correction, appeal and grievance workflows tested.
- [ ] Encryption, key management, backup/restore and incident response tested.
- [ ] Security assessment findings remediated and accepted by accountable owners.
- [ ] Explicit project-owner approval for any real-data pilot and any external dispatch.

## Prototype-only acceptance criteria

- All demo fixtures remain fictional and clearly labelled.
- Humanitarian dashboard does not submit data or persist workflow progress.
- No live referral, messaging, eligibility decision or aid delivery path exists.
- Governance policy unit tests deny forbidden actions for all prototype roles.
- CI checks pass before this branch is considered ready for review.

**Conclusion:** Continue only with synthetic fixtures and design/testing work. Do not connect Supabase, external partners, real users, or production services as part of this step.
