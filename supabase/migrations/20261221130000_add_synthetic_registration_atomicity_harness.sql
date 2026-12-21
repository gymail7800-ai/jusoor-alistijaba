-- Development-only synthetic registration transaction harness.
-- Apply only to jusoor-dev after the isolated fixture migration. Never apply to production.
create table if not exists jusoor_security_test.submission_idempotency (
  idempotency_key text primary key,
  beneficiary_id uuid not null references jusoor_security_test.beneficiaries(id) on delete cascade,
  created_at timestamptz not null default now()
);
create table if not exists jusoor_security_test.rate_limit_buckets (
  bucket_key text primary key,
  window_started_at timestamptz not null,
  request_count integer not null check (request_count >= 0)
);
create or replace function jusoor_security_test.submit_synthetic_registration(
  p_idempotency_key text, p_rate_key text, p_head_name text, p_phone text,
  p_gov text, p_district text, p_camp text, p_family_size integer
) returns table(ref_code text, replayed boolean)
language plpgsql
security definer
set search_path = pg_catalog, jusoor_security_test
as $$
declare
  v_existing uuid;
  v_beneficiary_id uuid := gen_random_uuid();
  v_ref text := 'SYNTH-' || upper(substr(replace(gen_random_uuid()::text,'-',''),1,12));
  v_now timestamptz := clock_timestamp();
  v_count integer;
begin
  if p_idempotency_key is null or length(p_idempotency_key) < 16 or length(p_idempotency_key) > 128 then
    raise exception 'invalid idempotency key' using errcode='22023';
  end if;
  if p_rate_key is null or length(p_rate_key) < 8 then
    raise exception 'invalid rate key' using errcode='22023';
  end if;
  if coalesce(length(trim(p_head_name)),0) < 2 or coalesce(length(trim(p_phone)),0) < 7
     or coalesce(p_family_size,0) < 1 or p_family_size > 30 then
    raise exception 'invalid registration payload' using errcode='22023';
  end if;
  perform pg_advisory_xact_lock(hashtextextended(p_idempotency_key, 0));
  select i.beneficiary_id into v_existing from submission_idempotency i
    where i.idempotency_key=p_idempotency_key;
  if v_existing is not null then
    return query select b.ref_code, true from beneficiaries b where b.id=v_existing;
    return;
  end if;
  insert into rate_limit_buckets(bucket_key,window_started_at,request_count)
    values(p_rate_key,v_now,1)
  on conflict(bucket_key) do update set
    request_count = case when rate_limit_buckets.window_started_at <= v_now - interval '10 minutes'
      then 1 else rate_limit_buckets.request_count + 1 end,
    window_started_at = case when rate_limit_buckets.window_started_at <= v_now - interval '10 minutes'
      then v_now else rate_limit_buckets.window_started_at end
  returning request_count into v_count;
  if v_count > 5 then raise exception 'rate limit exceeded' using errcode='P0001'; end if;
  insert into beneficiaries(id,ref_code,organization_id,gov,district,camp,family_size,status)
    values(v_beneficiary_id,v_ref,'30000000-0000-4000-8000-000000000001',
      p_gov,p_district,p_camp,p_family_size,'pending');
  insert into beneficiary_pii(id,beneficiary_id,head_name,phone,consent_given,whatsapp_number,whatsapp_consent)
    values(gen_random_uuid(),v_beneficiary_id,trim(p_head_name),trim(p_phone),true,trim(p_phone),false);
  insert into submission_idempotency(idempotency_key,beneficiary_id)
    values(p_idempotency_key,v_beneficiary_id);
  return query select v_ref, false;
end;
$$;
revoke all on function jusoor_security_test.submit_synthetic_registration(text,text,text,text,text,text,text,integer)
  from public, anon, authenticated;
grant execute on function jusoor_security_test.submit_synthetic_registration(text,text,text,text,text,text,text,integer)
  to service_role;
revoke all on table jusoor_security_test.submission_idempotency, jusoor_security_test.rate_limit_buckets
  from public, anon, authenticated;
grant all on table jusoor_security_test.submission_idempotency, jusoor_security_test.rate_limit_buckets
  to service_role;
