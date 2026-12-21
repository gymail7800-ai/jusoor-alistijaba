# Public Registration Validation Core — Development Draft

## Scope

This change adds only a pure, deterministic TypeScript parser and synthetic unit tests. It does not add an HTTP handler, call Supabase, write records, or change frontend behavior.

## Validated fields

The parser accepts a strict allowlist corresponding to the current browser form contract: head name, contact phone, governorate, district, optional camp, household count inputs, housing type, priority, required affirmative general processing consent, optional WhatsApp number, and optional WhatsApp consent.

Unknown keys are rejected. In particular, callers cannot supply lifecycle status, registered_by, UUIDs, tracking references, review fields, or database linkage fields. Arabic and Persian digits are normalized for phone fields. Missing WhatsApp consent is treated as false, never affirmative.

## Deliberate non-decisions

This parser is not a release-ready endpoint contract. It deliberately does not:
- Set or change beneficiary lifecycle status (production currently defaults to active; no new lifecycle decision is made).
- Derive family_size; whether children_under5 are included in male/female counts remains a product decision.
- Set a maximum household count; the product owner must approve sensible bounds.
- Define consent wording, version, timestamp, or public-display consent.
- Verify CAPTCHA, apply durable rate limiting, enforce idempotency, generate tracking references, or persist data.
- Decide whether the current browser payload should be renamed or mapped differently before UI integration.

## Verification boundary

The Deno workflow runs only synthetic parser tests. It does not connect to Supabase or use credentials. A future HTTP endpoint must independently enforce request-size limits, origin policy, CAPTCHA, durable abuse controls, idempotency, transactional persistence, generic public responses, and server-side schema mapping. Do not deploy this parser as a registration service by itself.
