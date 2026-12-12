# V3 Preview Demo Authentication Review — 2026-12-09

**Scope:** `jusoor-v3-development` only. Read-only review of `index.html`; no application code, Supabase project, secrets, or production resources were changed.

## Executive decision

Do **not** connect the current browser login to the existing Supabase project. Keep V3 explicitly local/demo-only until an isolated Supabase environment and a real Auth + authorization migration are available.

## Confirmed findings in the current Preview

1. The login reads usernames and plaintext passwords from `state.accounts`, which is part of the browser's localStorage-backed application state.
2. The default demo accounts are created in client-side JavaScript, including a predictable administrator credential and predictable representative/donor credentials. These are demonstration credentials, not identities.
3. The logged-in identity and role are stored in `localStorage` under `jusoor_v3_user`. On reload, the application trusts that JSON object to determine `isAdmin()`, `isRep()`, `isDonor()`, and `canEdit()`.
4. Role checks and UI disabling are browser-side only. A user can modify localStorage or JavaScript; these checks do not authorize database operations.
5. The administrator interface can add, activate, deactivate, and delete demo accounts in local state. It does not establish trusted server-side identity or membership.
6. The app currently sets `const sb = null` and its cloud functions return without connecting. This preserves the intended local-only preview.
7. The beneficiary-similarity Edge Function requires a real Supabase Auth access token and independently resolves the authenticated user to exactly one active `app_users` row. The current demo session cannot satisfy that contract.

## Security boundary

The demo login may be used only to preview interface flows with synthetic data. It must not be described as secure authentication, and no permission inferred from it may protect real data or trigger real-world actions.

Do not simply add a Supabase URL and publishable/anon key to this page. The current Supabase project's previously audited permissive RLS policies make browser connectivity unsafe. A publishable key is not a substitute for correct RLS.

## Recommended migration sequence

### Gate 0 — Environment
- Use a local Supabase stack or an explicitly approved isolated development project.
- Build from reviewed migrations only; do not copy production beneficiary data.
- Do not create a paid project or incur recurring costs without explicit approval.

### Gate 1 — Auth adapter
- Introduce a small authentication adapter with explicit `demo` and `supabase` modes.
- Keep the default Preview mode local and visibly labelled as a demo.
- In Supabase mode, use Supabase Auth sign-in/sign-out/session refresh APIs only; never store passwords or trusted roles in application localStorage.
- Treat the Auth user ID as the identity anchor. Fetch the user's server-controlled profile/membership after authentication.
- Fail closed if the profile is missing, duplicated, inactive, pending, or has an unsupported role.
- Never accept role, active status, or organization ID from browser form fields or user metadata.

### Gate 2 — Authorization and data access
- Implement and test RLS for every exposed table before allowing browser data access.
- Enforce organization membership and action-level authorization in the database or trusted server endpoints, not by hiding buttons.
- Keep PII and beneficiary similarity checks behind authenticated server endpoints.
- Add durable rate limiting and safe audit metadata before exposing sensitive endpoints.

### Gate 3 — UI integration
- Replace demo account lookup only after the isolated Auth/RLS environment passes acceptance tests.
- Keep demo state and real Auth identities separate; do not migrate demo passwords or roles into Auth.
- Handle pending/suspended users, expired sessions, network errors, and failed profile lookups without granting access.
- Wire beneficiary similarity only after real Auth is enabled and the endpoint has been deployed to the isolated environment.

### Gate 4 — Acceptance
- Test anonymous, pending, active representative, donor, reviewer, and administrator scenarios with synthetic accounts.
- Verify direct REST/API requests cannot bypass UI restrictions or cross organization boundaries.
- Verify logout, refresh, token expiry, account suspension, and profile lookup failures.
- Record test evidence before any production-readiness claim.

## Immediate implementation decision

No change to `index.html` is made in this commit. Replacing the demo login with a pretend Auth adapter or wiring it to the live database would create a misleading security boundary. The next safe implementation step is to prepare a separate Auth adapter contract and tests that run without production credentials, then implement it against a local/isolated Supabase environment once that environment is approved.

## Verification status

- Source inspection: completed for `index.html` authentication, role checks, demo account management, localStorage identity, and cloud connection guard.
- Supabase connection: intentionally disabled in the Preview (`sb = null`).
- Auth migration: not implemented.
- Edge Function: source-only; not deployed or wired to the Preview.
- Database, secrets, production branch, and live user data: not modified or accessed by this review.
