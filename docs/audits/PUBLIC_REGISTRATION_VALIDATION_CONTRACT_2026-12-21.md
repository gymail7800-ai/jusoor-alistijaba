# Public registration validation contract — 2026-12-21

## Scope

Documentation-only audit of the current public registration form and its browser-side validation in `index.html` and `assets/app.js`. This document records the contract an eventual server endpoint must validate. It does not change the UI, database, production configuration, or registration lifecycle.

## Fields currently collected

| UI field | Current browser handling | Server-side contract implication |
|---|---|---|
| `head_name` | Required text; trimmed | Require a non-empty bounded string; define Unicode normalization and length limits explicitly. |
| `governorate` | Required select | Allow only the exact option values currently shipped by the form; reject unknown values. |
| `district` | Optional text; trimmed | Accept nullable/empty bounded text; normalize consistently. |
| `camp` | Required text; trimmed | Require a non-empty bounded string; do not trust it as a tenant or authorization boundary. |
| `males_count` | Required number, HTML min 0; parsed with `parseInt` | Require a finite integer >= 0 with a server-defined upper bound. |
| `females_count` | Required number, HTML min 0; parsed with `parseInt` | Require a finite integer >= 0 with a server-defined upper bound. |
| `children_under5` | Required number, HTML min 0; parsed with `parseInt` | Require a finite integer >= 0 with a server-defined upper bound. |
| `housing_type` | Required select | Allow only the exact shipped options. |
| `priority_level` | Required select; default is `عالية` | Allow only `حرجة`, `عالية`, or `متوسطة`; do not trust a client-supplied priority for eligibility decisions without policy review. |
| `whatsapp_number` | Normalized in browser, then checked against `^7\\d{8}$` | Revalidate server-side after canonical normalization; never rely on client validation. |
| `whatsapp_consent` | Checkbox defaults checked; optional to uncheck | Store the explicit boolean; do not infer consent from the default UI state. |
| `informed_consent` | Required checkbox | Require explicit `true`; persist the consent meaning and version server-side if the schema supports it. |

## Exact select values observed

- Governorate: مأرب، تعز، عدن، الحديدة، حجة، صنعاء، إب، ذمار، لحج، أبين، الضالع، شبوة، حضرموت، الجوف، صعدة، عمران، البيضاء، المحويت، ريمة، المهرة، سقطرى.
- Housing: خيمة، مأوى جماعي، مسكن مستأجر، عند أقارب/مستضيفين، مأوى طارئ / العراء.
- Priority: حرجة، عالية، متوسطة.

The server contract must treat these as versioned allowlists, not as free-form strings. If product owners change the form options, the endpoint and tests must be updated together.

## Validation gaps in the current browser flow

1. HTML `required` and `min=0` are client-side controls and can be bypassed.
2. Numeric parsing uses `parseInt`; the server must reject non-integer, negative, non-finite, and unreasonably large values rather than silently coercing.
3. No explicit upper bounds are declared for household counts or text lengths.
4. The form does not resolve whether `family_size` includes children under five. Current code computes `Math.max(1, males_count + females_count)`; this is a product/data-definition ambiguity, not something the endpoint should silently reinterpret.
5. WhatsApp consent is checked by default in the UI, so the server must persist the submitted explicit value and must not treat omission as consent.
6. The required general consent text explicitly says it is not permission to publish a name or household data. It must not be reused as public-display consent.
7. Current browser-generated tracking references use a small random four-digit suffix. The future server endpoint must generate a collision-safe reference and enforce uniqueness in the database.
8. The current online and offline browser paths write beneficiary and PII separately. The endpoint contract must keep the two writes atomic and idempotent.

## Recommended server request shape

Accept only an explicit allowlist of fields:

```json
{
  "head_name": "string",
  "governorate": "one allowed value",
  "district": "string or empty",
  "camp": "string",
  "males_count": 0,
  "females_count": 0,
  "children_under5": 0,
  "housing_type": "one allowed value",
  "priority_level": "one allowed value",
  "whatsapp_number": "canonical Yemeni mobile value",
  "whatsapp_consent": false,
  "informed_consent": true
}
```

This is a conceptual contract, not a live API. Reject unknown keys, server-owned fields (`id`, `ref_code`, `status`, `registered_by`, timestamps), and any client-supplied authorization or review decision.

## Required tests before implementation

- Each allowed select value accepted; unknown and altered values rejected.
- Missing/blank required strings rejected; overlong strings rejected.
- Numeric values: zero and valid integers accepted; negative, decimal, string, NaN-like, and over-limit values rejected.
- WhatsApp canonicalization tested against accepted and rejected formats, including whitespace and country prefix.
- General consent false/missing rejected; WhatsApp consent false remains valid and is preserved.
- Unknown JSON keys and server-owned fields rejected.
- Family-size calculation remains blocked on an explicit product decision.
- No public-display consent is inferred from the general consent checkbox.
- Validation errors are generic and do not echo submitted PII.

## Release boundary

This document does not authorize a production schema change, Edge Function deployment, RLS change, lifecycle transition, or frontend cutover. Implement only after the production schema mapping, consent contract, family-count definition, abuse controls, idempotency, and synthetic HTTP tests are complete.
