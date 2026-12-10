-- Least-privilege identity lifecycle writer grants.
-- Narrow the NOLOGIN/BYPASSRLS role to columns used by the repository adapter.

BEGIN;
REVOKE ALL ON TABLE public.organization_memberships,
  public.channel_bindings, public.identity_lifecycle_audit
FROM jusoor_identity_writer;

GRANT SELECT (id, organization_id, user_id, role, status,
              created_by, approved_by, approved_at)
  ON TABLE public.organization_memberships TO jusoor_identity_writer;
GRANT INSERT (organization_id, user_id, role, status, created_by)
  ON TABLE public.organization_memberships TO jusoor_identity_writer;
GRANT UPDATE (status, approved_by, approved_at, updated_at)
  ON TABLE public.organization_memberships TO jusoor_identity_writer;

GRANT SELECT (id, organization_id, user_id, platform, bot_ref,
              actor_ref_hash, status, activated_by, activated_at)
  ON TABLE public.channel_bindings TO jusoor_identity_writer;
GRANT INSERT (organization_id, user_id, platform, bot_ref, actor_ref_hash, status)
  ON TABLE public.channel_bindings TO jusoor_identity_writer;
GRANT UPDATE (status, activated_by, activated_at, revoked_at)
  ON TABLE public.channel_bindings TO jusoor_identity_writer;

GRANT INSERT (event_ref, action, organization_id, actor_user_id,
              target_user_id, resource_ref, occurred_at, reason_code)
  ON TABLE public.identity_lifecycle_audit TO jusoor_identity_writer;
COMMIT;