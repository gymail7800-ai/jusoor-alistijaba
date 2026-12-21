# Public Registration Write-Path Audit — 2026-12-21

## Scope and evidence

Read-only inspection of the current `main` branch files:
- `assets/app.js`
- `assets/js/sync.js`
- `index.html`

This audit reviews the browser-side registration and offline synchronization path against the verified production schema. No beneficiary records, names, phone numbers, or other live PII values were queried. No production data or configuration was changed.

## Confirmed blockers

### 1. Browser writes do not match the production schema

The current registration payload in `assets/app.js` uses fields including:
- Beneficiary row: `beneficiary_ref`, `governorate`, `informed_consent`, `review_status`, `similarity_reason`, `created_by`.
- PII row: `beneficiary_ref`, `camp`.

The inspected production contract instead uses:
- `beneficiaries.ref_code`, `gov`, `status`, `registered_by` and the other documented production columns.
- `beneficiary_pii.beneficiary_id` as a UUID foreign key to `beneficiaries.id`; `head_name`, phone and consent fields are held in the PII table.
- Production has no `review_status`, `similarity_reason`, `informed_consent`, or `beneficiary_ref` columns in these tables.

Consequently, the present client payload cannot be treated as a valid production registration contract. The browser-generated reference is not the production UUID relationship.

### 2. The online write is not atomic

The client sends two independent inserts:
1. Insert into `beneficiaries`.
2. Insert into `beneficiary_pii`.

If the first succeeds and the second fails, the code does not compensate or roll back the first write. The two records can therefore become inconsistent. Both operations must be moved behind one server-side transactional endpoint; the client must never orchestrate a multi-table PII write.

### 3. Offline fallback can misrepresent persistence

The client queues the two inserts separately in Dexie. `enqueueOffline` returns `false` when the local database is unavailable, but the submit path does not check that return value before showing a successful offline-save message. The queue can also replay one insert while the other fails, and there is no shared idempotency key to safely recover partial/repeated submissions.

The current queue must not be treated as a reliable registration store for PII. Until a secure offline design is approved, the UI should not claim a record was saved unless durable local persistence is positively confirmed, and it must clearly distinguish local draft storage from server acceptance.

### 4. Tracking reference generation is collision-prone

The browser generates a reference using a four-digit random suffix. This has a small finite namespace and no database-backed uniqueness/retry protocol. Tracking references must be generated server-side with a unique constraint and safe collision handling.

### 5. Client-side PII exposure and synchronization

`assets/js/sync.js` reads `select('*')` from both `beneficiaries` and `beneficiary_pii`, then builds a browser-side PII map. The browser should not receive the full PII table. Public and staff access must be separated; staff-only data must be returned by a narrowly scoped, authenticated server endpoint after server-side role and organization checks.

### 6. Consent evidence is incomplete

The form contains a general processing acknowledgement and a separate WhatsApp checkbox. The client writes `informed_consent: true`, but the production PII schema has `consent_given` and no inspected fields for consent text version or capture timestamp. The implementation needs a server-recorded consent value, policy/text version, and timestamp, and must preserve WhatsApp consent as a separate optional purpose. Do not infer public-display consent from either checkbox.

### 7. Household count validation needs a defined contract

The client computes `family_size` from male and female counts but does not include `children_under5` in that calculation. The product owner must define whether children under five are a subset of male/female counts (recommended data model: yes, avoid double-counting) or a separate additional count. Server-side validation must enforce the agreed invariant and non-negative bounded integers.

## Required target architecture

1. Public browser submits a bounded allowlist payload to a dedicated `beneficiary-registration` Edge Function only.
2. Edge Function validates origin, payload, consent, CAPTCHA, and durable abuse controls.
3. Server generates the unique tracking reference and UUID.
4. One database transaction inserts the beneficiary and linked PII row, with explicit idempotency handling.
5. The public response returns only a tracking reference and a generic receipt; it never returns PII or internal review details.
6. Staff review uses a separate authenticated route and server-verified active staff membership plus organization scoping.
7. Browser registry views never select the PII table. Public display uses only a separately approved, explicit opt-in projection.

## Release gates

Do not connect this path to production or deploy a public registration endpoint until all of the following pass:
- Exact production schema and lifecycle mapping is approved.
- Registration transaction and idempotency are exercised through HTTP in development.
- CAPTCHA and durable rate/concurrency controls are tested.
- Consent wording/version/timestamp is finalized.
- Staff authorization and organization isolation are tested with real Auth JWTs and synthetic accounts.
- Browser PII reads and direct table writes are removed.
- Offline behavior is redesigned and tested without false success messages.
- Security review and mobile end-to-end tests pass.

## Decision deliberately not made here

This audit does not change the production default `status = 'active'` or declare that `pending` is a supported lifecycle. The product owner must approve the intended state machine and staff transition rules before implementation.

## Safety boundary

Documentation only. No production schema, policy, function, data, or frontend code was changed by this audit.


## Development Edge Function inventory — verified 2026-12-21

The connected development project `jusoor-dev` (project ref `mvwngbgdjwwhfobfiudl`) was inspected using the Supabase Edge Function listing and a read of the only active function source.

- The project currently lists only `jusoor-ai-chat` as an active Edge Function.
- `jusoor-ai-chat` has JWT verification enabled and handles department guidance requests; its source does not implement beneficiary registration, beneficiary/PII inserts, registration idempotency, or a registration transaction.
- No `beneficiary-registration` Edge Function exists in the development project at the time of inspection.
- The existing chat function's in-memory request window is process-local and is not a durable registration abuse-control mechanism. It must not be reused or represented as satisfying registration rate-limit requirements.

Therefore, an HTTP registration test cannot yet be run against the development project: there is no registration endpoint to exercise. The next implementation unit must be a development-only registration Edge Function and its HTTP tests, after the production-shaped schema, state-machine decision, CAPTCHA provider/configuration, and durable rate/idempotency mechanism are resolved. Do not deploy it to production as part of this audit.

## Verification update

GitHub Actions for this audit commit completed successfully:
- `فحص الملفات`: success.
- `Check HTML JS`: success.

The same two checks also completed successfully for the adjacent registration validation and dev-fixture advisory commits. These are repository checks only; they do not constitute HTTP registration, Supabase deployment, CAPTCHA, or end-to-end proof.
