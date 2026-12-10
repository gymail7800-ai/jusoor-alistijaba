# Beneficiary Similarity Edge Function — Development Draft

**Status: source-only draft on `jusoor-v3-development`. Not deployed and not connected to the live Supabase project.**

## Purpose

Move the beneficiary similarity lookup behind an authenticated server endpoint so browser code no longer needs direct RPC access to a function that reads beneficiary PII.

Function path:

- `supabase/functions/beneficiary-similarity/index.ts`
- Shared input validation: `supabase/functions/beneficiary-similarity/_shared/validation.ts`
- Unit tests: `supabase/functions/beneficiary-similarity/validation_test.ts`

## Security behavior

1. Accepts POST only (plus CORS preflight). CORS uses an exact-origin allowlist from the server-only CORS_ALLOWED_ORIGINS environment variable; wildcard origin is not emitted.
2. Requires a Supabase Auth bearer token and validates it with `auth.getUser(token)`.
3. Does not trust browser localStorage roles, `user_metadata`, or caller-supplied user IDs.
4. Resolves exactly one `app_users` row by the authenticated UUID matching `auth_uid` or `auth_user_id`.
5. Allows only active `rep` or `admin` memberships; ambiguous, missing, inactive, and other roles are denied.
6. Uses the server-only `SUPABASE_SERVICE_ROLE_KEY` only inside the Edge Function to call the existing database lookup.
7. Returns only a boolean-like duplicate result and a generic review reason. It never returns `matched_ref`, names, phone numbers, or database error text.
8. Does not log request bodies or personal data.
9. Limits the request body to 4 KiB and validates field types and lengths.

## Existing database contract and limitations

The inspected database function signature is `check_beneficiary_similarity(text,text,text)` with parameters `p_phone`, `p_name`, and `p_camp`; its current result columns are `is_duplicate` and `matched_ref`.

The current SQL implementation compares the supplied phone to `beneficiary_pii.phone` (not `whatsapp_number`) and matches the name/camp fields. This draft deliberately does not change that SQL function or any database permissions. The UI must not pass a WhatsApp number as `phone` unless the database contract is separately reviewed and changed.

## Integration gate

The V3 Preview currently uses a localStorage-based demo login, not Supabase Auth. Therefore this function is intentionally **not wired into the V3 browser UI**. Calling it from that demo login would be unsafe and would fail authentication. A separate approved migration must first replace the demo login with real Supabase Auth and map users to `app_users`.

## Required before deployment

- Review and test this function in an isolated Supabase project or local Supabase stack.
- Confirm the deployed app uses Supabase Auth and that every allowed user has exactly one active `app_users` row.
- Add a durable per-user rate limit before exposing this endpoint; this draft has input-size limits but no distributed rate limiter.
- Review the existing SQL function's behavior and whether it should compare `phone`, `whatsapp_number`, or both.
- Configure CORS_ALLOWED_ORIGINS with the exact production frontend origins; do not use wildcard origins.
- Confirm Edge Function secrets are configured by an authorized operator. Never put the service-role key in GitHub source, browser code, or chat.
- Deploy only after explicit approval and then smoke-test with test-only accounts and synthetic data.
- Only after successful deployment and client migration, prepare a separate SQL change to revoke direct `anon` / `authenticated` execution on the old RPC.

## Verification status

The TypeScript source and Deno tests are committed as development artifacts. Eight pure input/CORS tests pass in GitHub Actions, and the Edge Function source passes Deno type-checking. These checks use no Supabase credentials and do not call the project. The Edge Function itself has not been executed against Supabase or deployed. No secrets were read or changed, and no database permissions or data were modified.
