# Remote registration API — encrypted intake contract

**Status:** development-only, unmounted router. It is not a public endpoint and does not store data by itself.

## Boundary
- `create_remote_registration_router` requires a trusted persistence adapter and an abuse guard supplied by the host.
- The request accepts only an encrypted envelope: AES-256-GCM metadata, a 96-bit nonce, key identifier, schema version, and authenticated ciphertext.
- Plaintext beneficiary fields, arbitrary extra fields, and client-supplied roles/identities are rejected.
- The API returns a registration reference only after the repository adapter confirms persistence.
- Repository and rate-limit failures fail closed with generic responses; internal errors are not returned.

## Important cryptographic limitation
This module validates the envelope shape; it does not encrypt data, decrypt data, manage keys, or prove that the ciphertext was produced correctly. A separately reviewed client/server cryptography design must define authenticated additional data, key rotation, key custody, replay handling, and recovery. Never put plaintext PII in task queue payloads, logs, or error messages.

## Activation gates
Before mounting this router:
1. Implement and independently review an authenticated-encryption client that encrypts before transmission.
2. Provide a server-side key registry and rotation/revocation process; never ship key material in the browser bundle.
3. Implement a durable repository with atomic idempotency and append-only registration events.
4. Implement distributed rate limiting, abuse detection, and safe proxy/IP handling.
5. Add retention/deletion, appeal/correction, consent, and incident-response controls.
6. Run privacy/security tests and a dedicated staging review with synthetic data.

No Supabase schema is changed by this API contract. No route is mounted by `main.py`; no real registration is accepted by the current service.