# Public registration Edge Function — Turnstile integration scaffold

## Scope and safety

This is a **non-deployed scaffold** for the future public registration endpoint. It is stacked on the development-only atomic persistence harness and must not be merged/deployed as a production registration service until every release gate below is closed.

The endpoint:
- Requires an exact allowed browser Origin.
- Requires a valid `Idempotency-Key` header (16–128 URL-safe characters).
- Enforces a 16 KiB body limit and the strict registration allowlist parser.
- Verifies Cloudflare Turnstile server-side using `TURNSTILE_SECRET_KEY`, expected hostname, and action `jusoor_registration`.
- Fails closed if the edge proxy does not provide `cf-connecting-ip`; it does not trust browser-supplied forwarded-IP headers.
- Derives a non-PII rate bucket key using a server-side pepper and calls the service-role-only atomic dev RPC.
- Returns a generic error without database/provider details and never logs submitted personal data.
- Requires explicit server configuration for numeric bounds, rate policy, and family-size semantics.

## Required environment configuration (not set here)

- `CORS_ALLOWED_ORIGINS`: comma-separated exact HTTPS origins.
- `TURNSTILE_SECRET_KEY`: secret key from the Cloudflare Turnstile widget; store only as a Supabase Edge Function secret.
- `TURNSTILE_EXPECTED_HOSTNAME`: exact registered hostname.
- `REGISTRATION_RATE_KEY_SECRET`: high-entropy server-only pepper.
- `REGISTRATION_RATE_LIMIT_MAX` and `REGISTRATION_RATE_LIMIT_WINDOW_SECONDS`: rate policy requiring owner/security approval.
- `REGISTRATION_MAX_COUNT` and `REGISTRATION_MAX_FAMILY_SIZE`: numeric bounds requiring product approval.
- `REGISTRATION_FAMILY_SIZE_MODE`: must be explicitly selected as `adults_only` or `all_members`. No choice has been made in this PR.
- `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`: dev project server-side credentials only.

The Turnstile **site key** is public and belongs in the browser widget when frontend integration is implemented. The secret key must never enter the repository or browser.

## Important dependency

The RPC name `submit_jusoor_dev_registration_atomic` exists only in the development project and the stacked dev-only migration. It writes only to synthetic fixture tables. It is not a production RPC. Do not deploy this handler to production or point it at production credentials.

## Not completed

- No Turnstile widget/site key configured in the frontend.
- No secret values were requested, stored, or committed.
- No Edge Function deployment or production changes.
- No frontend submit integration or browser E2E test.
- No production rate-limit values, count bounds, or family-size interpretation selected.
- No lifecycle status override; database fixture default remains unchanged.
