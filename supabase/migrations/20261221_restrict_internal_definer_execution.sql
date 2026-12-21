-- Restrict internal SECURITY DEFINER functions from browser roles.
-- Applied to production on 2026-12-21 and verified via has_function_privilege.
-- Keep authenticated access to policy helpers and staff review workflow.
REVOKE EXECUTE ON FUNCTION public.is_app_admin() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.is_app_admin() TO authenticated;

REVOKE EXECUTE ON FUNCTION public.is_verified_portal_staff() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.is_verified_portal_staff() TO authenticated;

REVOKE EXECUTE ON FUNCTION public.staff_review_displaced_request(uuid,text,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.staff_review_displaced_request(uuid,text,text) TO authenticated;

-- Trigger/event-trigger functions are not browser RPC endpoints.
REVOKE EXECUTE ON FUNCTION public.notify_telegram() FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.rls_auto_enable() FROM PUBLIC, anon, authenticated;
