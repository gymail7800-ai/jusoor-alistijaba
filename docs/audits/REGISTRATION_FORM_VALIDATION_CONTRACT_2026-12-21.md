# Registration Form Contract Audit — 2026-12-21

## Scope

Documentation-only inspection of the public registration form in `index.html` and its submit path in `assets/app.js`, compared with the production-shaped schema evidence already recorded in the registration schema audits.

This change does not alter application code, database schema, access policies, production data, or registration lifecycle. In particular, it does not decide whether a new record should be `active` or `pending`.

## Form fields observed

| UI field | Browser-side behavior | Current payload destination |
|---|---|---|
| Head of household / representative name | Required; trimmed; no explicit length bound in submit handler | `beneficiary_pii.head_name` |
| Governorate | Required select; fixed list of Yemen governorates | Currently sent as `beneficiaries.governorate`; production column is `gov` |
| District | Optional text; trimmed; no explicit length bound | `beneficiaries.district` |
| Camp / gathering | Required text; trimmed; no explicit length bound | `beneficiaries.camp` and currently also PII payload |
| Males | Required number input, min=0; parsed with `parseInt` | `beneficiaries.males_count` |
| Females | Required number input, min=0; parsed with `parseInt` | `beneficiaries.females_count` |
| Children under five | Required number input, min=0; parsed with `parseInt` | `beneficiaries.children_under5` |
| Housing type | Required select; five fixed options | `beneficiaries.housing_type` |
| Priority | Required select; critical/high/medium labels | `beneficiaries.priority_level` |
| WhatsApp number | Required; normalized then checked against `^7\\d{8}$` | `beneficiary_pii.phone` and `whatsapp_number` |
| WhatsApp consent | Checkbox defaults checked; optional | `beneficiary_pii.whatsapp_consent` |
| Data-processing acknowledgement | Required checkbox; must be checked in submit handler | Currently sent as `beneficiaries.informed_consent`; production-shaped schema has `beneficiary_pii.consent_given` |

## Confirmed validation gaps

1. **Text bounds are not explicit in the submit handler.** Name, district, and camp need server-side maximum lengths and normalization rules. Browser `required` is not a security boundary.
2. **Numeric bounds are incomplete.** HTML `min=0` is client-side only. Server validation must reject negative, fractional, non-finite, malformed, and unreasonable counts, and define a defensible maximum family size.
3. **Family-size semantics are inconsistent.** Current code sets `family_size = max(1, males_count + females_count)`, while children under five are submitted separately. The product owner must define whether children are already included in male/female totals or are additional before changing this calculation.
4. **Consent mapping is wrong for the observed production contract.** The UI acknowledgement is currently emitted as `informed_consent`; production-shaped PII schema has `consent_given`. The server contract must map the acknowledgement explicitly and must not infer public-display consent from it.
5. **WhatsApp consent is separate.** It must remain independent from general data-processing consent. An unchecked WhatsApp box must not block registration or be silently converted to consent.
6. **Governorate naming differs.** UI submits `governorate`; production schema uses `gov`. The server must map an allowlisted UI value to the actual database column.
7. **Camp duplication is unnecessary.** Camp is a non-PII operational field in the beneficiary row; the current PII payload also includes camp. Avoid copying it into the PII table unless a documented operational requirement justifies it.
8. **Client-generated reference is not authoritative.** The current random four-digit suffix is collision-prone. The server must generate the unique public tracking reference and bind the PII row by beneficiary UUID.
9. **No client-supplied actor identity is trustworthy.** The current `created_by` value is derived in the browser. A future server endpoint must derive any authenticated actor from a verified JWT, and must not trust a browser field.
10. **No public-display consent is present in this form.** The existing acknowledgement explicitly says it does not authorize publication. The public ticker must continue to require its separate, verified consent data source; never infer permission from this form.

## Server-side contract requirements

- Accept only an explicit allowlist of fields matching this form; reject unknown keys.
- Normalize and validate all strings, enum values, numbers, and the Yemen WhatsApp format on the server.
- Preserve the distinction between data-processing consent and WhatsApp contact consent.
- Store the data-processing acknowledgement in the correct consent field and record a version/timestamp only if the schema and privacy policy are deliberately extended to support them.
- Generate the beneficiary UUID and unique tracking reference server-side.
- Insert the beneficiary and linked PII atomically using `beneficiary_id`.
- Make retries idempotent and apply durable rate limits and CAPTCHA before production exposure.
- Return a generic receipt containing only the tracking reference; do not return PII.
- Keep the record status/lifecycle unchanged until the product owner explicitly decides and a separate reviewed migration is prepared.

## Open product decisions (not resolved by this audit)

- Does `family_size` include children under five, or are those children counted in addition to males/females?
- What maximum values should be accepted for household counts, and what text-length limits are operationally appropriate?
- What consent text version and retention evidence are required by the operating policy?
- Which trusted staff workflow, if any, is responsible for later verification? This audit does not change the current `active` database default or decide an alternative.

## Acceptance criteria for implementation

- Server tests cover every required field, enum, malformed number, boundary value, optional WhatsApp consent, missing general consent, unknown keys, and malformed phone.
- Contract tests prove exact mapping to the production-shaped schema.
- Atomicity and idempotency tests prove that retries cannot create duplicate beneficiary/PII pairs.
- No public browser query can read beneficiary PII.
- No production deployment occurs until CAPTCHA, durable abuse controls, auth boundaries, and HTTP-level tests pass.

## Evidence and limitations

- Form controls and submit behavior were inspected in `index.html` and `assets/app.js` on `main`.
- Production column mappings are based on the previously recorded schema inspection and PR #99 / PR #101 evidence.
- This is a static code/schema contract audit, not a live end-to-end test. No beneficiary records or PII values were accessed.
