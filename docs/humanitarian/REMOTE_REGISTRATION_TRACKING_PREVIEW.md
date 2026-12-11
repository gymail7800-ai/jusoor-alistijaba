# Remote Registration Tracking Preview

- `remote-registration-tracking-preview.html` is a static, mobile-first Arabic RTL demonstration of reference-number lookup.
- Only two hard-coded synthetic references are recognized: `DEMO-REG-0001` and `DEMO-REG-0002`.
- No API, database, browser storage, external requests, personal data, or real case status is involved.
- Unknown references return a generic not-found message; the interface must never imply that a real request exists.
- Before operational use, tracking references must be random, unguessable, rate-limited, non-enumerable, and bound to a verified safe contact channel or authenticated account. Avoid exposing sensitive case details through reference-only lookup.
- Any real intake or tracking requires approved privacy/safeguarding assessment, partner mandate, server-side authorization, tenant isolation, retention/deletion procedures, and security testing.
