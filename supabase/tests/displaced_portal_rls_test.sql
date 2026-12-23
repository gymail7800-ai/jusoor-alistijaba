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


-- Verify that RLS is paired with the intended SQL grants and RPC boundaries.
do $$
declare
  v_table text;
begin
  foreach v_table in array array[
    'registration_requests', 'request_pii', 'family_members',
    'request_needs', 'request_messages', 'request_audit_log'
  ] loop
    if has_table_privilege('anon', format('public.%I', v_table), 'select') then
      raise exception 'anon unexpectedly has SELECT on public.%', v_table;
    end if;
    if not has_table_privilege('authenticated', format('public.%I', v_table), 'select') then
      raise exception 'authenticated is missing SELECT on public.% (staff RLS policy cannot be used)', v_table;
    end if;
  end loop;

  if has_function_privilege('anon', 'public.is_verified_portal_staff()', 'execute') then
    raise exception 'anon unexpectedly can execute the staff verification helper';
  end if;
  if not has_function_privilege('authenticated', 'public.is_verified_portal_staff()', 'execute') then
    raise exception 'authenticated cannot execute the staff verification helper';
  end if;
  if has_function_privilege('anon', 'public.staff_review_displaced_request(uuid,text,text)', 'execute') then
    raise exception 'anon unexpectedly can execute staff review RPC';
  end if;
  if not has_function_privilege('authenticated', 'public.staff_review_displaced_request(uuid,text,text)', 'execute') then
    raise exception 'authenticated cannot execute staff review RPC';
  end if;
end;
$$;
