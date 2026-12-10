# Identity Store Draft — Static Guard Tests

The SQL schema is intentionally not a migration and has not been applied. This stage adds Python static guard tests that check the draft continues to express its reviewed invariants:

- memberships reference Supabase Auth users and organizations;
- one membership per organization/user pair and explicit activation approval;
- channel binding uses a fixed-length actor HMAC digest, not a raw actor identifier;
- channel binding references the corresponding membership;
- RLS is enabled and forced;
- browser roles receive no table grants; only the provisional server role has explicit table privileges;
- the verification SQL remains catalog/read-only.

These tests are regression guards for the text of the draft. **They are not PostgreSQL parser tests, database integration tests, or proof that the SQL executes successfully.** A disposable isolated Supabase/PostgreSQL project is still required for syntax, catalog, grants, RLS-bypass, and negative-access testing. No connection or credentials are embedded here.
