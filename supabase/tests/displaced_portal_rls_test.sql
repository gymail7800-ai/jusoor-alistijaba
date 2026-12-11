-- RLS & Privacy Isolation Verification for Displaced Portal Draft Schema
do $$
declare
  v_unprotected int;
begin
  select count(*) into v_unprotected
  from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public'
    and c.relname in (
      'registration_requests', 'request_pii', 'family_members',
      'request_needs', 'request_messages', 'request_audit_log'
    )
    and c.relrowsecurity = false;

  if v_unprotected > 0 then
    raise exception 'All displaced portal tables must have RLS enabled';
  end if;
end;
$$;
