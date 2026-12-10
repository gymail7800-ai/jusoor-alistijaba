# V3 Preview Security Review — 2026-12-10

## Scope and method

Static, read-only review of the published `v3-preview.html` on `main` and the repository's preview validation workflow. No production database, beneficiary records, secrets, or live services were accessed. No application code or production configuration was changed.

This review is limited to the browser prototype. It is not a penetration test or a production security certification.

## Confirmed findings

### 1. Browser-only identity and authorization — Critical for real-world use

The preview stores the current identity in browser `localStorage` under `jusoor_v3_user`. Role checks such as `isAdmin()`, `isDonor()`, and `isRep()` are performed in client-side JavaScript. A user controlling their browser can edit local storage or invoke page functions directly.

**Impact:** UI role restrictions do not provide server-side access control. The preview must not be used to authorize real beneficiary, donor, or staff operations.

**Required remediation before production:**
- Replace demo login with server-verified Supabase Auth/JWT.
- Resolve role and active membership from trusted server-side records on every protected operation.
- Enforce tenant and record access with reviewed RLS policies.
- Keep service-role credentials exclusively in trusted server runtime; never in browser code.

### 2. Plaintext demo credentials in browser state — Critical for real-world use

The preview initializes demo account records containing usernames and passwords in client-side JavaScript and persists account state in `localStorage`.

**Impact:** These are public demo credentials, not secure credentials. Anyone who can inspect the page or browser storage can discover or alter them.

**Required remediation before production:**
- Remove demo credentials and demo-account bootstrap from any production build.
- Use password hashing and managed authentication; never store passwords in browser storage.
- Add a build-time guard that fails production packaging if demo credentials or demo-auth code are present.

### 3. Data persistence is local to one browser — High

The preview uses `localStorage` for operational state, accounts, and notifications. Its Supabase client is deliberately disconnected (`const sb = null`).

**Impact:** Data is not shared reliably between users or devices, is editable by the browser user, and may be lost when browser data is cleared. It cannot serve as an authoritative operational record or audit trail.

**Required remediation before production:**
- Use a separately provisioned, isolated backend and synthetic test data for integration.
- Define server-side transactions, audit events, authorization, backups, and recovery before accepting real records.
- Keep the preview disconnected from the legacy production project until the security remediation gate is approved.

## Additional review required

### 4. Dynamic HTML rendering

The page contains multiple `innerHTML` rendering paths, some of which interpolate state or form-derived values. Several values are escaped with an `esc()` helper, but this review did not establish that every interpolation is context-safe.

**Required remediation:**
- Inventory every HTML sink and its interpolated values.
- Prefer `textContent`, DOM node creation, and safe attribute assignment.
- Where templating remains, apply context-specific escaping for HTML text, attributes, URLs, and JavaScript contexts; do not treat one generic escape function as universally safe.
- Add automated tests with synthetic hostile strings for all user-controlled fields and stored records.

### 5. Follow-up on the development branch — 2026-12-10

A second static pass was performed against `jusoor-v3-development:index.html`; these changes were not merged to `main` and do not alter the published preview.

Changes made on the development branch:
- HTML-escaped dynamic gap references in donor, field, transparency-log, and certificate output.
- HTML-escaped certificate numbers, family counts, recipient counts, and supplier-offer duration text at their HTML insertion points.
- Added validation for persisted gap/offer IDs and allowed gap statuses before accepting preview state from localStorage. Account IDs used in generated controls are also constrained.
- Added regression checks for hostile HTML input, tampered IDs/statuses, and guest/donor/rep/admin UI helper behavior.

CI evidence on commit `78f935dd4e939b0bf83e9766dc22b5516f928b8a`:
- `Validate Jusoor V3 Preview` run `48476369311`: success.
- `Validate V3 preview` run `48476369293`: success.

The validation output still reports 16 `innerHTML` assignment occurrences across 12 source lines for continued context-by-context review. These tests are static/synthetic checks; they are not browser end-to-end tests, do not prove all HTML/attribute/URL contexts safe, and do not establish backend authorization. Client-side roles remain bypassable by a user controlling the browser.

### 6. Browser-based regression tests — 2026-12-10

Added Playwright/Chromium tests in `scripts/test_preview_browser.cjs`, executed in a separate CI job against the local preview only. The tests use synthetic records and do not contact Supabase or external services.

Verified on commit `4056491b0ae4585c885fe352724a1fcb79b2bd3`:
- Guest read-only controls: pass.
- Donor UI controls: pass.
- Field representative UI controls: pass.
- Admin UI controls: pass.
- Synthetic hostile stored text remains inert in rendered HTML: pass.
- Direct `localStorage` role tampering exposes admin UI: test passes as an expected demonstration of the known demo-auth bypass, **not** as a security success.

CI:
- `Validate Jusoor V3 Preview` run `48511219181`: success; both preview safety and browser test jobs passed.
- `Validate V3 preview` run `48511219154`: success.

These browser tests cover the current preview's UI behavior only. They do not validate server-side authorization, because the preview has no trusted authorization backend. The localStorage bypass remains an explicit production blocker.

## Release decision

**NO-GO for real users, beneficiary data, donor transactions, or production operations.**

The published page is a development/demo preview only. Successful GitHub Pages deployment and JavaScript syntax checks do not establish authentication, authorization, data integrity, privacy, or production readiness.

## Safe next sequence

1. Keep the preview explicitly labeled as demo and disconnected from production services.
2. Implement server-side authentication and authorization in the isolated development environment.
3. Add automated XSS/context-escaping tests using synthetic data.
4. Provision and test an isolated backend; do not reuse the legacy production database as a test target.
5. Re-run security, tenant-isolation, approval, audit, backup/restore, and acceptance tests before considering any production change.

## Evidence inspected

- `main:v3-preview.html` — browser identity, local storage, demo account bootstrap, and disconnected Supabase client.
- `main:.github/workflows/validate-v3-preview.yml` — syntax and preview-safety validation workflow.
- GitHub Pages deployment run `48474891418` — build and deploy jobs completed successfully. This verifies publication only, not application security.
