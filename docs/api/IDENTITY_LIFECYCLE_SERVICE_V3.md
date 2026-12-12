# Identity Lifecycle Service — Jusoor V3

Status: development-only application service and repository contract. No live database writes or channel integrations.

## Implemented service operations

- Invite a member into an organization with an `invited` state.
- Activate an invitation only through a different administrator, recording approver and timestamp.
- Suspend an active membership or revoke an existing membership using a fixed reason code.
- Request a channel binding using an HMAC-SHA256 digest of the platform actor identifier.
- Activate a pending channel binding only after both the digest matches and an injected channel proof verifier confirms ownership.
- Revoke a pending or active channel binding by its owner or an authorized organization administrator.

## Security boundaries

- The service accepts only a `VerifiedIdentity` produced by the existing identity resolver; it does not authenticate tokens itself.
- Organization scope and role come from that verified identity, never from message payload fields.
- Only roles with `manage_members` can administer memberships.
- Self-approval is denied. Assigning `system_admin` is deliberately excluded from ordinary invitations and requires a separate bootstrap process.
- Raw channel actor identifiers are hashed before persistence and are not included in lifecycle audit events.
- Proof tokens and actor identifiers are passed only to the injected verifier at confirmation time; the verifier implementation must not log them.
- Every repository mutation is specified to commit the state change and metadata-only audit event atomically in one transaction.
- Reason codes are enumerated; free-form reason text and personal details are not accepted.

## Added files

- `services/ai-engine/jusoor_ai_engine/identity_lifecycle.py`
- `services/ai-engine/tests/test_identity_lifecycle.py`

## Not implemented / not live

- No SQL write adapter or database transaction implementation.
- No invitation delivery, email/SMS/Telegram challenge generation, or platform proof verifier.
- No secret loading or HMAC key rotation mechanism.
- No HTTP API, frontend, LangBot callback, or CrewAI tool exposure.
- No persistent audit table or production event sink.
- No schema migration or Supabase project changes.

The current schema draft has no key-version column for actor hashes. Rotating the HMAC key therefore requires a planned rebind/rehash migration before any production use. The current service is a tested orchestration contract, not an authorization boundary by itself.
