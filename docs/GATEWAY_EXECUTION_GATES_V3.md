# Jusoor V3 — Gateway Execution Gates

## Status

A server-side execution-gate application service and synthetic unit tests have
been added on `jusoor-v3-development`. This is an injected contract only:
there is no mounted HTTP route, production dispatcher, approval database
adapter, or CrewAI connection.

## Gate order

Every agent-facing handler must use this order:

1. The queue worker verifies a private channel session using the durable session
   guard. Group chats are rejected before the handler is called.
2. The gateway re-resolves the current user, organization, and role from a
   trusted server-side membership resolver.
3. It verifies that the resolved subject and organization exactly match the
   authorized session. Client-supplied identity and role are never accepted.
4. It validates the requested action against the closed role capability matrix.
5. It resolves data classification from trusted server-side metadata. The
   inbound message and intent object cannot set or lower data classification.
6. Record-bound actions require a record reference and a fresh server-side
   assignment/access check.
7. Consequential actions require a separate human approval authority.
8. Only after all gates pass is the injected action dispatcher called.

## Human approval contract

The approval adapter must atomically consume a one-time approval that is bound
to the organization, exact action, exact record (when applicable), and original
requester. The approver must be a different active human with the required
approval capability. Expired, revoked, replayed, cross-organization, or
self-approved grants must be rejected. An unavailable approval service fails
closed.

The current implementation is only a protocol. No approval records, routes,
or database tables have been created. Until a trusted adapter is implemented,
all consequential actions are denied.

## Data classification

The classifier is a server-side port. It must derive classification from
trusted record metadata and the data sources that the action would access.
The AI role remains limited to synthetic/de-identified input and advisory
drafts; it cannot write business records, approve actions, or trigger delivery.
A classifier error or unknown classification blocks execution.

## Record scope

The following actions require a record reference and fresh server-side access
verification: view assigned record, update own draft, upload evidence, submit
for verification, verify gap, approve publication, submit funding pledge,
submit supplier offer, compare supplier offers, record delivery evidence, and
submit delivery for review.

Organization and record checks must be repeated at execution time; UI hiding
and LLM intent classification are not authorization.

## Dispatcher boundary

The dispatcher is an injected server-only port and must route only to a fixed
allowlist of application actions. It must not accept arbitrary tool names,
shell commands, SQL, URLs, or user-selected plugin calls. Agent output is data,
not authority. Any external delivery, payment, beneficiary update, or other
consequential operation needs its own domain validation, idempotency, audit,
and approval controls.

## Important integration constraints

- The queue worker's `process_one_authorized` path is the only acceptable
  agent-facing entry point; it performs the session check before the injected
  handler.
- Do not use `process_one` for business actions or CrewAI dispatch.
- The authorized queue handler must call `GatewayExecutionService.execute`
  with the authorized session and a narrowly validated `ExecutionIntent`.
- Principal resolution, data classification, record access, approval consumption,
  and action dispatch are all injected dependencies. They must be implemented
  against dedicated server-only adapters before mounting or enabling runtime.
- Human approval is consumed before dispatch. A production implementation must
  also add idempotent dispatch/outcome reconciliation so a process crash cannot
  cause an ambiguous repeated business action.
- Do not log raw message text, beneficiary data, tokens, or raw channel IDs.

## Tests

Synthetic unit tests cover current membership/role resolution, session-to-user
binding, organization mismatch, role denial, server-derived classification,
record-scope verification, human-approval denial/acceptance, AI data boundaries,
and dispatch failure. They do not prove any live Supabase, LangBot, or CrewAI
integration.

## Non-actions

No live database, Supabase Auth settings, secrets, production beneficiary data,
LangBot server, CrewAI runtime, deployment, merge, or production branch was
accessed or changed.
