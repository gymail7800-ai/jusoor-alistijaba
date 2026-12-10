-- DRAFT ONLY. Supporting indexes for the isolated jusoor-dev schema.
-- These indexes cover foreign keys flagged by Supabase performance advisors.
-- No data or permissions are changed.

BEGIN;
CREATE INDEX IF NOT EXISTS channel_bindings_activated_by_idx
  ON public.channel_bindings (activated_by);
CREATE INDEX IF NOT EXISTS gateway_approval_events_actor_user_idx
  ON public.gateway_approval_events (actor_user_id);
CREATE INDEX IF NOT EXISTS gateway_approval_requests_approver_user_idx
  ON public.gateway_approval_requests (approver_user_id);
CREATE INDEX IF NOT EXISTS gateway_approval_requests_requester_user_idx
  ON public.gateway_approval_requests (requester_user_id);
CREATE INDEX IF NOT EXISTS gateway_execution_events_organization_idx
  ON public.gateway_execution_events (organization_id);
CREATE INDEX IF NOT EXISTS gateway_execution_outbox_requester_user_idx
  ON public.gateway_execution_outbox (requester_user_id);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_actor_user_idx
  ON public.identity_lifecycle_audit (actor_user_id);
CREATE INDEX IF NOT EXISTS identity_lifecycle_audit_target_user_idx
  ON public.identity_lifecycle_audit (target_user_id);
CREATE INDEX IF NOT EXISTS organization_memberships_approved_by_idx
  ON public.organization_memberships (approved_by);
CREATE INDEX IF NOT EXISTS organization_memberships_created_by_idx
  ON public.organization_memberships (created_by);
COMMIT;
