# Synthetic Registration Transaction Harness — 2026-12-21

## Environment and boundary

Executed only in the separate `jusoor-dev` project, schema `jusoor_security_test`. The schema is private and not exposed through the Data API. Test values are synthetic; no production beneficiary rows or PII were read or copied.

## What was added

- A private idempotency table with a unique request key.
- A durable rate-limit bucket table using a 10-minute window.
- A server-side SQL harness that writes the beneficiary and linked PII row in one database transaction.
- A generated synthetic reference returned to the caller.
- Function execution restricted to `service_role`; `anon` and `authenticated` cannot execute it.

This is a development test harness, not a deployed public registration endpoint. It must never be treated as production-ready code or applied to production.

## Verified tests

1. **Successful atomic write:** one synthetic beneficiary and exactly one linked PII row were created.
2. **Idempotent retry:** repeating the same key returned the same reference with `replayed=true`; it did not create a second beneficiary or PII row.
3. **Rate limiting:** five requests in the test window were accepted; the sixth was rejected.
4. **Rejected-request accounting:** the failed sixth request did not commit an extra rate-counter increment (the transaction rolled back).
5. **Atomic rollback:** a temporary test trigger deliberately failed the PII insert; the enclosing submission function rolled back the earlier beneficiary insert. The temporary trigger and trigger function were removed after the test.
6. **Privilege boundary:** `anon_can_execute=false`, `authenticated_can_execute=false`, `service_role_can_execute=true`.

Observed post-test counts: 8 synthetic beneficiary rows, 8 linked PII rows, 6 idempotency rows, and 2 rate-limit buckets. These are test-only records in `jusoor-dev`.

## Remaining gaps

- No HTTP Edge Function or browser integration was deployed or exercised.
- No real Auth JWT, CAPTCHA/Turnstile, abuse-resistant client identity, or cross-instance HTTP concurrency test was run.
- The fixture uses a fixed synthetic organization and simplified fields; it is not a complete mirror of the production schema.
- The current production browser registration/sync code still has the documented schema mismatch and direct PII access pattern.

## Next gate

Build a dedicated Edge Function in the development project that validates a public request, derives a trustworthy rate-limit identity, calls a transaction-safe database operation, and returns only a non-sensitive tracking reference. Then test it over HTTP with synthetic payloads before proposing any production migration. Keep public registration and staff review authorization as separate paths.
