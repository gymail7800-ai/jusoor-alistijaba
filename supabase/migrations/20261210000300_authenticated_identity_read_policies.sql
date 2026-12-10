-- Authenticated users may read only their own membership and active organization.
-- All writes and sensitive gateway/identity tables remain backend-only.
-- The backend NOLOGIN roles retain their narrow, separately granted capabilities.

BEGIN;

CREATE POLICY organization_memberships_read_self
  ON public.organization_memberships
  FOR SELECT
  TO authenticated
  USING (user_id = (SELECT auth.uid()));

CREATE POLICY organizations_read_active_membership
  ON public.organizations
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.organization_memberships AS membership
      WHERE membership.organization_id = organizations.id
        AND membership.user_id = (SELECT auth.uid())
        AND membership.status = 'active'
    )
  );

GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT ON TABLE public.organizations,
  public.organization_memberships TO authenticated;

-- Explicitly retain the deny-by-default boundary for browser roles.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER
  ON TABLE public.organizations, public.organization_memberships
  FROM anon, authenticated;

REVOKE ALL ON TABLE public.channel_bindings,
  public.identity_lifecycle_audit,
  public.gateway_approval_requests,
  public.gateway_approval_events,
  public.gateway_execution_outbox,
  public.gateway_execution_events
  FROM PUBLIC, anon, authenticated, service_role;

COMMIT;
