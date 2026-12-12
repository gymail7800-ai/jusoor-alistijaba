# Remote registration correction and appeal API

**Status:** development-only, unmounted router. It is not a live beneficiary endpoint.

The router accepts only a bounded appeal category, an idempotency key, and the same AES-256-GCM encrypted envelope contract used by remote registration. It rejects plaintext correction details and unknown fields. Supported categories are correction, eligibility review, duplicate record, and access/privacy.

The host must inject a trusted append-only repository and abuse guard. The repository is responsible for verifying that the registration exists, enforcing the caller's authority/ownership, and atomically deduplicating the idempotency key. The router returns a receipt only after the adapter confirms the append.

## Non-negotiable activation gates
- No mounting until authentication/ownership proof is designed and tested; registration references alone are not authorization.
- The encrypted envelope contract is not an encryption implementation or key-management system.
- Keep appeals append-only; corrections create a new version/event and must not overwrite the original record.
- Provide accessible status tracking and a fair correction/appeal path; never auto-reject an appeal solely from an AI score.
- Add retention, audit, rate limiting, abuse handling, and independent security review.
- Test only with synthetic records until a separately approved staging deployment.

No production database, Supabase project, Render service, external channel, or live beneficiary data is touched.