-- RLS & Privacy Isolation Verification for Displaced Portal Draft Schema
do $$
declare
  v_protected int;
begin
  select count(*) into v_protected
  from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public'
    and c.relname in (
      'registration_requests', 'request_pii', 'family_members',
      'request_needs', 'request_messages', 'request_audit_log'
    )
    and c.relrowsecurity = true;

  if v_protected <> 6 then
    raise exception 'Expected 6 displaced portal tables with RLS enabled, found %', v_protected;
  end if;
end;
$$;
