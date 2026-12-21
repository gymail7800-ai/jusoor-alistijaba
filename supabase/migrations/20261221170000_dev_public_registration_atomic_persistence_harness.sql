-- DEV-ONLY: atomic public-registration persistence harness.
-- Apply only to jusoor-dev. Never deploy or apply this migration to production.
create table if not exists jusoor_registration_contract_test.submission_idempotency (
  idempotency_key text primary key,
  payload_hash text not null check (payload_hash ~ '^[a-f0-9]{64}$'),
  beneficiary_id uuid not null
    references jusoor_registration_contract_test.beneficiaries(id) on delete cascade,
  created_at timestamptz not null default now()
);

create table if not exists jusoor_registration_contract_test.rate_limit_buckets (
  bucket_key text primary key,
  window_started_at timestamptz not null,
  request_count integer not null check (request_count >= 0)
);

alter table jusoor_registration_contract_test.submission_idempotency enable row level security;
alter table jusoor_registration_contract_test.rate_limit_buckets enable row level security;

revoke all on table
  jusoor_registration_contract_test.submission_idempotency,
  jusoor_registration_contract_test.rate_limit_buckets
from public, anon, authenticated;
grant all on table
  jusoor_registration_contract_test.submission_idempotency,
  jusoor_registration_contract_test.rate_limit_buckets
to service_role;

create or replace function public.submit_jusoor_dev_registration_atomic(
  p_idempotency_key text,
  p_payload_hash text,
  p_rate_key text,
  p_max_requests integer,
  p_window_seconds integer,
  p_head_name text,
  p_phone text,
  p_gov text,
  p_district text,
  p_camp text,
  p_family_size integer,
  p_males_count integer,
  p_females_count integer,
  p_children_under5 integer,
  p_housing_type text,
  p_priority_level text,
  p_whatsapp_number text,
  p_whatsapp_consent boolean
) returns table(ref_code text, replayed boolean)
language plpgsql
security definer
set search_path = pg_catalog, public, jusoor_registration_contract_test
as $$
declare
  v_existing_id uuid;
  v_existing_hash text;
  v_ref text;
  v_beneficiary_id uuid := gen_random_uuid();
  v_count integer;
  v_now timestamptz := clock_timestamp();
begin
  if p_idempotency_key is null
     or length(p_idempotency_key) < 16
     or length(p_idempotency_key) > 128 then
    raise exception 'invalid idempotency key' using errcode = '22023';
  end if;
  if p_payload_hash is null or p_payload_hash !~ '^[a-f0-9]{64}$' then
    raise exception 'invalid payload hash' using errcode = '22023';
  end if;
  if p_rate_key is null or p_rate_key !~ '^[a-f0-9]{64}$' then
    raise exception 'invalid rate key' using errcode = '22023';
  end if;
  if p_max_requests is null or p_max_requests < 1 or p_max_requests > 100
     or p_window_seconds is null or p_window_seconds < 1 or p_window_seconds > 86400 then
    raise exception 'invalid rate policy' using errcode = '22023';
  end if;
  if coalesce(length(trim(p_head_name)), 0) < 2
     or coalesce(length(trim(p_phone)), 0) < 7
     or coalesce(length(trim(p_gov)), 0) < 2
     or coalesce(length(trim(p_district)), 0) < 2
     or coalesce(p_family_size, 0) < 1
     or coalesce(p_males_count, -1) < 0
     or coalesce(p_females_count, -1) < 0
     or coalesce(p_children_under5, -1) < 0
     or coalesce(length(trim(p_housing_type)), 0) < 2
     or coalesce(length(trim(p_priority_level)), 0) < 2
     or p_whatsapp_consent is null then
    raise exception 'invalid registration payload' using errcode = '22023';
  end if;

  perform pg_advisory_xact_lock(hashtextextended('idem:' || p_idempotency_key, 0));
  select i.beneficiary_id, i.payload_hash
    into v_existing_id, v_existing_hash
    from jusoor_registration_contract_test.submission_idempotency i
   where i.idempotency_key = p_idempotency_key;
  if v_existing_id is not null then
    if v_existing_hash <> p_payload_hash then
      raise exception 'idempotency key payload mismatch' using errcode = '22023';
    end if;
    select b.ref_code into v_ref
      from jusoor_registration_contract_test.beneficiaries b
     where b.id = v_existing_id;
    if v_ref is null then
      raise exception 'idempotency record inconsistent' using errcode = 'P0001';
    end if;
    return query select v_ref, true;
    return;
  end if;

  perform pg_advisory_xact_lock(hashtextextended('rate:' || p_rate_key, 0));
  insert into jusoor_registration_contract_test.rate_limit_buckets
    (bucket_key, window_started_at, request_count)
  values (p_rate_key, v_now, 1)
  on conflict (bucket_key) do update set
    request_count = case
      when jusoor_registration_contract_test.rate_limit_buckets.window_started_at
           <= v_now - make_interval(secs => p_window_seconds) then 1
      else jusoor_registration_contract_test.rate_limit_buckets.request_count + 1
    end,
    window_started_at = case
      when jusoor_registration_contract_test.rate_limit_buckets.window_started_at
           <= v_now - make_interval(secs => p_window_seconds) then v_now
      else jusoor_registration_contract_test.rate_limit_buckets.window_started_at
    end
  returning request_count into v_count;
  if v_count > p_max_requests then
    raise exception 'rate limit exceeded' using errcode = 'P0001';
  end if;

  v_ref := 'JUS-DEV-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 16));
  insert into jusoor_registration_contract_test.beneficiaries (
    id, ref_code, gov, district, camp, family_size,
    males_count, females_count, children_under5, housing_type, priority_level
  ) values (
    v_beneficiary_id, v_ref, trim(p_gov), trim(p_district), nullif(trim(coalesce(p_camp, '')), ''),
    p_family_size, p_males_count, p_females_count, p_children_under5,
    trim(p_housing_type), trim(p_priority_level)
  );

  insert into jusoor_registration_contract_test.beneficiary_pii (
    beneficiary_id, head_name, phone, consent_given, whatsapp_number, whatsapp_consent
  ) values (
    v_beneficiary_id, trim(p_head_name), trim(p_phone), true,
    nullif(trim(coalesce(p_whatsapp_number, '')), ''), p_whatsapp_consent
  );

  insert into jusoor_registration_contract_test.submission_idempotency
    (idempotency_key, payload_hash, beneficiary_id)
  values (p_idempotency_key, p_payload_hash, v_beneficiary_id);

  return query select v_ref, false;
end;
$$;

revoke all on function public.submit_jusoor_dev_registration_atomic(
  text, text, text, integer, integer, text, text, text, text, text, integer,
  integer, integer, integer, text, text, text, boolean
) from public, anon, authenticated;
grant execute on function public.submit_jusoor_dev_registration_atomic(
  text, text, text, integer, integer, text, text, text, text, text, integer,
  integer, integer, integer, text, text, text, boolean
) to service_role;
