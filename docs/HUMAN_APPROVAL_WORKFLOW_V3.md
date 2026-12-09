# Jusoor V3 — Human Approval Workflow

## Status

A server-side approval workflow contract, PostgreSQL DB-API adapter, isolated
schema draft, unit tests, and ephemeral PostgreSQL integration workflow have
been added to `jusoor-v3-development`.

This is not a live service. No approval API route is mounted, no production
database has been changed, and no approval secrets have been loaded.

## Approval lifecycle

1. An authenticated requester with an active organization membership and the
   capability for the consequential action creates a pending approval request.
2. The request expires after ten minutes.
3. A different active human in the same organization approves or rejects it.
4. The approver's current role is re-read from PostgreSQL under row locks and
   must be in the explicit approver-role allowlist for that action.
5. The requester executes the exact same action, organization, record and
   message intent. A server-held HMAC key produces a digest; message text itself
   is never stored in approval tables.
6. The approved request is locked and changed to consumed in the same
   transaction as its append-only audit event. Replays and concurrent second
   consumers fail.

## Separation of duties

| Action | Requester capability | Eligible independent approver |
|---|---|---|
| submit_for_verification | field_agent | reviewer |
| verify_gap | reviewer | reviewer |
| approve_publication | reviewer | reviewer |
| submit_funding_pledge | donor | reviewer or system_admin |
| submit_supplier_offer | procurement_officer | reviewer or system_admin |
| compare_supplier_offers | procurement_officer | reviewer or system_admin |
| record_delivery_evidence | delivery_officer | reviewer |
| submit_delivery_for_review | delivery_officer | reviewer |
| manage_members | system_admin | system_admin |
| manage_system_settings | system_admin | system_admin |

The requester and approver must be different user IDs. Membership status and
roles are checked again inside the approval transaction. Cross-organization,
inactive, changed-role, self-approved, expired, rejected, consumed, revoked,
mismatched-intent, and replayed requests are denied. If either party loses
the required active membership or role after approval, the approval is marked
revoked and cannot be consumed.

## Exact intent binding

The approval digest is HMAC-SHA256 over a canonical representation of:
- digest format version;
- requester ID and organization ID;
- action name;
- record reference;
- exact message intent.

The key is injected into the server process and must contain at least 32 bytes.
There is no environment-variable or secret-store integration in this slice.
Key provisioning, rotation/versioning, and invalidation of outstanding
approvals during key rotation remain release gates. Do not reuse the channel
actor/session HMAC keys for approval digests.

## PostgreSQL isolation and privileges

Draft schema: `supabase/drafts/20261209_human_approvals_schema.sql`.

It creates:
- `gateway_approval_requests`: minimal request state and HMAC intent digest;
- `gateway_approval_events`: append-only metadata events.

Both tables have RLS enabled and forced. Browser roles and service_role receive
no access. The dedicated `jusoor_approval_service` role is NOLOGIN and
BYPASSRLS; it can read/lock membership rows, insert approval requests, update
only approval lifecycle columns, and append approval events. It cannot change
membership status or role and cannot update/delete audit events.

This role is privileged and must be granted only to a reviewed backend login.
Never expose it to browser code, channel adapters, AI agents, or service_role.

## Integration with execution gate

`GatewayExecutionService` consumes approval through the
`HumanApprovalService.consume_approval` contract and passes the exact message
intent for digest comparison. An approval is consumed before dispatcher entry.
The approval service and PostgreSQL adapter are still injected components;
the API for requesting/approving them is not mounted.

A production dispatcher still needs idempotency and outcome reconciliation:
a crash after consuming approval but before completing the action must not
cause an ambiguous duplicate operation. Approval consumption alone does not
guarantee exactly-once external delivery or financial execution.

## Tests

Unit tests cover action capability, active actors, record requirements, HMAC
intent binding, and gateway consumption. Ephemeral PostgreSQL tests cover
request/approve/reject/expire/consume, one-time use, concurrent consumers,
self-approval, wrong approver role, cross-organization access, role changes,
membership checks, audit events, RLS and narrow grants.

These tests do not validate a live Supabase Auth setup, a production secret
manager, a mounted API, or any real business operation.

## Non-actions

No current Supabase database, Auth configuration, secrets, beneficiary data,
LangBot server, CrewAI runtime, production branch, merge, or deployment was
accessed or changed.
