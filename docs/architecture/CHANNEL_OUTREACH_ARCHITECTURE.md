# Jusoor Public Outreach & Channel Architecture

**Status:** development design only. No social account is connected and no message is scheduled or sent.
**Applies to:** future public awareness and registration guidance for Telegram, WhatsApp, Facebook, TikTok, and the public website.

## 1. Product boundary

The public website remains the single authoritative remote-registration entry point. Social channels are distribution and support surfaces: they publish verified public information and direct people to the official registration site. They must not become alternate databases for applications, beneficiary lists, identity documents, or case decisions.

Keep public outreach separate from private case communications. A public post must never contain applicant names, phone numbers, case references, household details, precise locations, or information that could reveal a person's status.

## 2. Channel adapter model

Implement one provider-neutral publishing interface with channel-specific adapters:

- Telegram: approved channel/group posts; bot replies only to permitted public FAQs or approved private status flows.
- WhatsApp: approved Business Platform templates and opt-in messaging only; no scraping groups or importing member lists.
- Facebook: Page publishing and approved moderation workflows; no unsolicited direct messages.
- TikTok: approved public video/caption publishing workflow; comments are triaged, not treated as registration submissions.
- Website: canonical announcements, privacy notice, registration instructions, service-status notices, and accessible FAQ.

Each adapter must declare capabilities, rate limits, provider policy constraints, supported media, authentication method, delivery receipt semantics, and whether it supports edits/deletes. A missing or expired credential disables only that adapter and raises an audited alert.

## 3. AI editorial workflow

1. Research agent drafts a public information brief from approved, attributable sources.
2. Communications agent creates channel-specific variants from the same approved facts.
3. Safeguarding agent checks privacy, misleading promises, discrimination, urgency manipulation, and unsafe contact instructions.
4. Governance service checks source provenance, approved claims, destination URL allowlist, and content policy version.
5. The system stores an immutable draft/version and a preview for review.
6. Publishing remains disabled until an authorized person approves the campaign and separately enables the relevant channel connector.
7. After approval, a scheduler may publish within per-channel quotas and approved time windows; delivery receipts and failures are recorded.
8. The analytics agent reports aggregate reach/engagement and registration referral counts without joining public engagement identities to beneficiary records.

## 4. Safe autonomy boundaries

Autonomous without external side effects:
- draft content and translations;
- adapt approved facts to channel formats;
- check links and detect stale announcements;
- prepare a calendar and recommend publication windows;
- classify public comments into FAQ, misinformation, abuse, safeguarding concern, or possible urgent support;
- prepare aggregate campaign reports.

Requires separate authorization before activation:
- connecting social accounts or creating API credentials;
- publishing, editing, or deleting public posts;
- replying to users or sending direct/private messages;
- launching paid promotion or spending advertising budget;
- collecting opt-ins or changing contact lists;
- linking campaign analytics to registration or case data.

Never automate:
- promises of guaranteed assistance or selection;
- public disclosure of beneficiary identities or case status;
- mass unsolicited messaging, group scraping, or purchased contact lists;
- political persuasion, targeted exploitation of vulnerability, or fabricated urgency;
- payment requests through personal accounts or unverified links.

## 5. Content and safeguarding controls

- Every factual claim has a source, owner, review date, and expiry/recheck date.
- Public posts clearly distinguish registration availability, eligibility assessment, funding availability, and actual delivery; these are not interchangeable.
- Use plain Arabic first, with accessible translations where approved. Avoid collecting sensitive details in comments.
- Provide one canonical HTTPS registration URL and warn users about impersonation and unofficial payment requests.
- Comments asking for help receive a safe, generic instruction to use the official website; never ask them to post personal data publicly.
- Urgent safeguarding reports are routed to a restricted queue; they are not handled by public comment automation.
- Measure false information, complaints, opt-outs, and harm signals alongside reach.

## 6. Data separation

The outreach service stores campaign content, approval records, provider post IDs, timestamps, delivery receipts, and aggregate metrics. It does not store registration payloads or beneficiary PII. Any referral measurement uses short-lived, non-identifying campaign codes and aggregate counts. No cross-channel identity graph is permitted.

## 7. Resilience and incident response

- Use idempotency keys per campaign, channel, and content version.
- Treat uncertain publish outcomes as unknown and reconcile provider state before retrying.
- Enforce bounded retries, rate limits, circuit breakers, and a global kill switch.
- Pause a channel on credential compromise, policy violation, suspicious account activity, privacy leakage, or repeated provider errors.
- Keep a human-readable incident record and a rollback plan for correcting harmful or inaccurate posts.

## 8. Delivery sequence

1. Public content policy, source register, safeguarding checklist, and canonical website URL.
2. Offline mock adapters and synthetic campaign tests.
3. Draft calendar, approval workflow, audit trail, and preview dashboard.
4. Read-only provider capability discovery after explicit account-connection approval.
5. One channel pilot after separate publishing approval.
6. Expand channel by channel only after delivery, opt-out, moderation, and incident controls pass acceptance tests.

**Current implementation status:** this document is a design contract only. It does not connect accounts, create secrets, publish content, send messages, or incur costs.
