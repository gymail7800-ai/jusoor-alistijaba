-- Run only against jusoor-dev after the dev-only harness migration.
-- All inserted synthetic rows are rolled back at the end of this script.
begin;
set local role service_role;

do $$
declare
  v_key text := gen_random_uuid()::text;
  v_ref1 text;
  v_ref2 text;
  v_replayed1 boolean;
  v_replayed2 boolean;
  v_key2 text := gen_random_uuid()::text;
  v_key3 text := gen_random_uuid()::text;
  v_key4 text := gen_random_uuid()::text;
  v_rejected boolean := false;
  v_rate_rejected boolean := false;
  v_rows integer;
begin
  select ref_code, replayed into v_ref1, v_replayed1
  from public.submit_jusoor_dev_registration_atomic(
    v_key, repeat('a',64), repeat('d',64), 10, 600,
    'أسرة اختبارية', '967770000001', 'مأرب', 'مدينة مأرب', 'مخيم تجريبي',
    5, 2, 3, 1, 'خيمة', 'متوسطة', '770000001', false
  );
  if v_replayed1 then raise exception 'first call unexpectedly replayed'; end if;

  select ref_code, replayed into v_ref2, v_replayed2
  from public.submit_jusoor_dev_registration_atomic(
    v_key, repeat('a',64), repeat('d',64), 10, 600,
    'أسرة اختبارية', '967770000001', 'مأرب', 'مدينة مأرب', 'مخيم تجريبي',
    5, 2, 3, 1, 'خيمة', 'متوسطة', '770000001', false
  );
  if not v_replayed2 or v_ref1 <> v_ref2 then raise exception 'idempotent replay failed'; end if;

  begin
    perform * from public.submit_jusoor_dev_registration_atomic(
      v_key, repeat('c',64), repeat('d',64), 10, 600,
      'أسرة اختبارية', '967770000001', 'مأرب', 'مدينة مأرب', 'مخيم تجريبي',
      5, 2, 3, 1, 'خيمة', 'متوسطة', '770000001', false
    );
    raise exception 'payload mismatch was accepted';
  exception when sqlstate '22023' then
    v_rejected := true;
  end;
  if not v_rejected then raise exception 'payload mismatch rejection missing'; end if;

  perform * from public.submit_jusoor_dev_registration_atomic(
    v_key2, repeat('a',64), repeat('e',64), 2, 600,
    'أسرة اختبارية 2', '967770000002', 'مأرب', 'مدينة مأرب', null,
    4, 1, 3, 0, 'خيمة', 'متوسطة', null, false
  );
  perform * from public.submit_jusoor_dev_registration_atomic(
    v_key3, repeat('a',64), repeat('e',64), 2, 600,
    'أسرة اختبارية 3', '967770000003', 'مأرب', 'مدينة مأرب', null,
    4, 1, 3, 0, 'خيمة', 'متوسطة', null, false
  );
  begin
    perform * from public.submit_jusoor_dev_registration_atomic(
      v_key4, repeat('a',64), repeat('e',64), 2, 600,
      'أسرة اختبارية 4', '967770000004', 'مأرب', 'مدينة مأرب', null,
      4, 1, 3, 0, 'خيمة', 'متوسطة', null, false
    );
    raise exception 'rate limit was not enforced';
  exception when sqlstate 'P0001' then
    v_rate_rejected := true;
  end;
  if not v_rate_rejected then raise exception 'rate limit rejection missing'; end if;

  select count(*) into v_rows
  from jusoor_registration_contract_test.beneficiaries b
  join jusoor_registration_contract_test.beneficiary_pii p on p.beneficiary_id=b.id
  where b.ref_code = v_ref1;
  if v_rows <> 1 then raise exception 'beneficiary and PII atomic pair missing'; end if;
end;
$$;

rollback;
