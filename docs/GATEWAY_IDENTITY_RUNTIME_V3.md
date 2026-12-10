# Jusoor Gateway Identity Runtime — V3

Status: development-only composition and unit tests. Not deployed or connected to the current Supabase project.

## Implemented

- `SupabaseJWKSProvider` derives the standard JWKS endpoint from an exact HTTPS Supabase project issuer.
- `SupabaseJWKSHTTPFetcher` performs HTTPS requests with certificate validation, redirects rejected, a short timeout, a 64KB response ceiling, and strict JSON response checks. The fetcher is fixed to the issuer-derived URL.
- It rejects non-Supabase hosts, custom ports, credentials, query strings, fragments, malformed key sets, duplicate key IDs, and JWKs containing private key material.
- The cache is thread-safe and cannot exceed 600 seconds. Expired keys are not used if refresh fails. Unknown key IDs trigger a throttled refresh.
- `SupabaseJWTVerifier` verifies asymmetric RS256/ES256 signatures, exact issuer, audience, expiry, and required claims. It does not trust user metadata or client-supplied role claims.
- `GatewayIdentityRuntime` hashes a raw channel actor identifier with injected HMAC key material before creating the channel context. The resolver then checks the signed-in Supabase subject against the active channel binding and active organization membership.
- `build_postgres_gateway_identity_runtime` composes the verifier and read-only PostgreSQL repository without reading environment variables or loading secrets.

## Database role separation

- `jusoor_identity_reader`: NOLOGIN, table-scoped SELECT on memberships and channel bindings only. No audit access and no writes.
- `jusoor_identity_writer`: separate NOLOGIN lifecycle role with narrowly scoped mutation privileges and append-only audit INSERT/SELECT.
- Both roles use BYPASSRLS because the draft forces RLS and defines no browser-facing policies. This remains privileged access: each role must be granted only to a dedicated server login, never to anon/authenticated or browser code. The login must explicitly `SET ROLE` to the intended backend role and must not inherit the other role.
- The reader connection factory must establish a dedicated backend connection and set `jusoor_identity_reader`. Do not use postgres, service_role, or the lifecycle writer for identity resolution.

## Required production injection

1. An exact issuer such as `https://<project-ref>.supabase.co/auth/v1`.
2. A JWKS fetcher that uses TLS certificate validation, a short network timeout, redirects disabled, a small response-size limit, and JSON content validation.
3. A connection factory backed by a secret manager, using a dedicated login that can assume only `jusoor_identity_reader`. The connection must explicitly set that role and must not inherit the writer role.
4. A random HMAC key of at least 32 bytes stored in a server-side secret manager. Never commit it, expose it to the browser, or pass it to AI agents.
5. A trusted channel adapter that supplies platform, bot reference, and raw actor ID from verified provider metadata—not from message text, query parameters, or browser fields.

## Important limitations

- The code provides a bounded HTTP JWKS fetcher, but no connection pool, secret manager, HTTP route, or production process startup. Database connection and secret injection must be implemented and reviewed in the hosting environment.
- Only standard `.supabase.co` project issuers are accepted. Custom Auth domains need a separately reviewed allowlist and configuration.
- Symmetric HS256 signing keys are deliberately rejected. If the project still uses HS256, use the Supabase Auth server's token validation endpoint or migrate to asymmetric signing keys; do not copy a signing secret into this service.
- The selected organization reference is an internal trusted-context parameter. Never populate it from an untrusted channel payload.
- HMAC key versioning, rotation, and binding rehash/rebind migration remain outstanding.
- The localStorage demo login in the V3 browser preview is not Supabase Auth and cannot authenticate to this runtime.
- No live Supabase SQL, Auth settings, secrets, Edge Functions, deployment, or production data were changed or accessed.

## Verification

Unit tests cover issuer allowlisting, bounded HTTPS fetch behavior, cache expiry and refresh, unknown key throttling, stale-key rejection, private/duplicate JWK rejection, HMAC channel binding, and fail-closed resolution. The disposable PostgreSQL workflow separately checks the read-only reader role's grants. Passing CI does not prove live Supabase Auth or deployment integration.
