# Server identity and authorization boundary (design skeleton)

**Status:** synthetic-only contract and unit tests; not connected to routes or a live identity provider.

## What this adds

- A server-side IdentityVerifier interface. Its adapter must verify signature, issuer, audience, expiry/not-before, token type, and revocation before returning claims.
- An immutable principal resolved only from verifier output (sub, tenant_id, role). Client-supplied role and tenant fields are never accepted as identity evidence.
- Fail-closed handling for missing, invalid, malformed, or unknown identity claims.
- Object-level tenant equality checks on every case action, followed by the existing least-privilege role policy.
- Explicit denials remain in force for referral dispatch, eligibility decisions, aid delivery, case closure, and user administration.
- Tests for invalid identity, missing tenant scope, tenant mismatch/IDOR, role escalation attempts, auditor restrictions, and forbidden high-impact actions.

## Deliberate limitations

This is not JWT validation, authentication middleware, a session store, tenant database enforcement, or a production security boundary. The verifier is an interface only; there is no implementation, secret, token, user account, or live route integration. The authorization function must be called with a resource tenant ID loaded from a trusted server-side record—not copied from the request.

The current API shared bearer-token demo gate is unchanged. Do not treat it as per-user identity or multi-tenant authorization. No Supabase, Render, n8n, CrewAI dispatch, external partner, or real-person data is connected.

## Required before route integration

1. Select and configure a trusted identity provider with verified issuer/audience and key rotation.
2. Implement and independently test the verifier, including revocation and clock-skew behavior.
3. Load resource ownership/tenant scope from the database and enforce it in database queries/RLS as well as application code.
4. Add per-route authentication dependencies and object-level authorization for reads and writes.
5. Add durable, access-controlled audit records and monitoring without logging credentials or sensitive case payloads.
6. Complete DPIA, safeguarding and partner mandate reviews, independent penetration testing, and explicit project-owner approval.

**Release decision: no-go for real-person data and operational use.**
