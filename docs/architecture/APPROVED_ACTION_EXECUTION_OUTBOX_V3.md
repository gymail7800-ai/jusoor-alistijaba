# Jusoor V3 — Approved Action Execution Outbox

## Status

This is the durable-storage foundation for approved consequential actions.
The SQL is a **draft only** in `supabase/drafts/20261210_execution_outbox_schema.sql`.
It has not been applied to live Supabase. No dispatcher or external action is
connected by this change.

## Failure being addressed

The earlier flow consumed a one-time human approval and then called a dispatcher.
A process crash between those operations could leave an approval consumed with
no durable record that the action still needed processing. Conversely, blindly
retrying after an uncertain network outcome could duplicate a business effect.

## Intended transaction

The future server adapter must perform these operations atomically in one
PostgreSQL transaction:

1. Lock the matching approved request and re-check requester/approver
   memberships, role, expiry, action, record, and exact HMAC intent digest.
2. Change approval state to `consumed` and append its audit event.
3. Insert exactly one `gateway_execution_outbox` row keyed uniquely by
   `approval_id`, with stable `idempotency_key = approval:<approval UUID>`.
4. Append the queued execution event.
5. Commit. If any insert/audit step fails, the approval consumption rolls back.

A retried enqueue call must return the existing outbox reference for that same
consumed approval; it must not create a second row or a second idempotency key.

## Outbox state machine

| State | Meaning |
|---|---|
| queued | Durable work exists and has not been claimed. |
| processing | A worker owns a time-limited lease and token. |
| succeeded | Handler reported a durable result reference. |
| failed | Handler confirmed a definitive failure with a safe error code. |
| unknown | Outcome may have occurred but cannot be safely established. Requires reconciliation. |

A worker claims queued rows with `FOR UPDATE SKIP LOCKED`, increments the
attempt count, and writes a fresh lease token. Every completion must match the
same execution ID and lease token. A stale worker cannot overwrite a newer
decision.

## Critical exactly-once limitation

A database outbox alone cannot guarantee exactly-once external effects. If an
external system accepts a request and the worker crashes before recording
success, the database cannot know whether the effect happened. Therefore:

- Every real downstream adapter must accept and enforce the stable
  `idempotency_key` at the point where the effect occurs.
- A timed-out or expired worker lease must become `unknown`, not be blindly
  re-queued.
- `unknown` requires a reconciliation query against the downstream system
  before any retry.
- Until downstream idempotency and reconciliation exist, no real external
  dispatch is permitted.

## Privilege boundary

The draft defines a NOLOGIN/BYPASSRLS approval adapter role that can insert
minimal outbox metadata, and a separate NOLOGIN/BYPASSRLS worker role with
narrow lifecycle-column updates. Browser roles receive no access. These
privileged roles must only be inherited by separately reviewed backend logins.

The outbox stores only organization/requester/action/record references, the
existing HMAC digest, stable idempotency key, status, leases, and safe result
metadata. It never stores message text, raw channel actor IDs, or beneficiary
data.

## Tests and remaining work

The SQL draft is exercised only in ephemeral PostgreSQL CI after the identity
and human-approval drafts. The current development branch now includes:

- A transactional approval-consume-plus-enqueue repository method. Approval
  consumption, audit event, unique outbox row, and queued event commit or roll
  back together.
- Idempotent enqueue retries that return the same execution reference,
  idempotency key, and current persisted status (including processing,
  succeeded, failed, or unknown).
- A lease-based worker using FOR UPDATE SKIP LOCKED, attempt counters,
  token-bound completion, and append-only execution events.
- Fresh authorization checks for the consumed approval and both active
  memberships before a handler may run.
- Expired leases and ambiguous handler outcomes transition to unknown;
  they are never automatically re-dispatched.
- Ephemeral PostgreSQL tests for rollback, duplicate and concurrent enqueue,
  concurrent worker claims, stale tokens, authorization denial, worker
  failures, unknown outcomes, and requester-scoped status reads.

The AI Engine now provides `idempotent_effect_adapter.py`, a strict port
contract requiring downstream adapters to implement `execute_once` and
receive the stable outbox idempotency key. Its synthetic conformance tests
verify key propagation, retry reuse, and fail-closed behavior for missing or
invalid adapters. This is an adapter contract and fake test only: it does not
prove that any external provider honors idempotency, and no provider is
connected.

The worker now includes a provider-evidence reconciliation path for `unknown`
rows. It loads only the execution metadata needed to look up the stable
idempotency key, and records `succeeded` or `failed` only when the provider
returns definitive evidence. Provider errors, invalid responses, and
`not_found` leave the row `unknown`; none of these paths dispatch or retry an
action. A confirmed resolution appends a distinct `reconciled_succeeded` or
`reconciled_failed` event so the audit history distinguishes provider
reconciliation from ordinary worker completion. This remains an injected
adapter contract, not a connected provider.

The remaining production blockers are downstream adapters that enforce the
stable idempotency key at the actual external-effect boundary, reconciliation
against each downstream system for unknown outcomes, deployment/runtime
wiring, key provisioning/rotation, and a real isolated Supabase target with
reviewed schema, Auth, RLS, grants, and acceptance tests. Until those gates
are completed, no real external dispatch, production rollout, or migration
of the live Supabase project is authorized.
