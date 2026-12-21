-- Isolated synthetic-only RLS fixture for beneficiary access design.
-- Applied only to the jusoor-dev project. Never run against production.
create schema jusoor_security_test;
revoke all on schema jusoor_security_test from public, anon, authenticated;
grant usage on schema jusoor_security_test to authenticated, service_role;
create table jusoor_security_test.app_users (
  id uuid primary key, auth_user_id uuid not null unique, organization_id uuid not null,
  role text not null check (role in ('rep','reviewer','admin','donor')),
  status text not null check (status in ('active','pending','suspended')),
  is_active boolean not null default true
);
create table jusoor_security_test.beneficiaries (
  id uuid primary key, ref_code text not null unique, organization_id uuid not null,
  gov text not null, district text not null, camp text,
  family_size integer not null check (family_size > 0),
  status text not null default 'pending', duplicate_flag boolean not null default false,
  created_at timestamptz not null default now()
);
create table jusoor_security_test.beneficiary_pii (
  id uuid primary key,
  beneficiary_id uuid not null unique references jusoor_security_test.beneficiaries(id) on delete cascade,
  head_name text not null, phone text, national_id_hash text,
  consent_given boolean not null default false, whatsapp_number text,
  whatsapp_consent boolean not null default false, created_at timestamptz not null default now()
);
alter table jusoor_security_test.app_users enable row level security;
alter table jusoor_security_test.beneficiaries enable row level security;
alter table jusoor_security_test.beneficiary_pii enable row level security;
create policy test_app_users_read_self on jusoor_security_test.app_users
  for select to authenticated
  using (auth_user_id = (select auth.uid()) and status = 'active' and is_active = true);
create policy test_beneficiaries_read_org on jusoor_security_test.beneficiaries
  for select to authenticated
  using (exists (
    select 1 from jusoor_security_test.app_users u
    where u.auth_user_id = (select auth.uid())
      and u.organization_id = beneficiaries.organization_id
      and u.status = 'active' and u.is_active = true
      and u.role in ('rep','reviewer','admin')
  ));
create policy test_beneficiary_pii_read_org on jusoor_security_test.beneficiary_pii
  for select to authenticated
  using (exists (
    select 1
    from jusoor_security_test.beneficiaries b
    join jusoor_security_test.app_users u on u.organization_id = b.organization_id
    where b.id = beneficiary_pii.beneficiary_id
      and u.auth_user_id = (select auth.uid())
      and u.status = 'active' and u.is_active = true
      and u.role in ('rep','reviewer','admin')
  ));
grant select on jusoor_security_test.app_users, jusoor_security_test.beneficiaries,
  jusoor_security_test.beneficiary_pii to authenticated;
grant all on jusoor_security_test.app_users, jusoor_security_test.beneficiaries,
  jusoor_security_test.beneficiary_pii to service_role;
insert into jusoor_security_test.app_users
  (id, auth_user_id, organization_id, role, status, is_active)
values
  ('10000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','rep','active',true),
  ('10000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000002','30000000-0000-4000-8000-000000000002','rep','active',true),
  ('10000000-0000-4000-8000-000000000003','20000000-0000-4000-8000-000000000003','30000000-0000-4000-8000-000000000001','rep','pending',false);
insert into jusoor_security_test.beneficiaries
  (id, ref_code, organization_id, gov, district, camp, family_size)
values
  ('40000000-0000-4000-8000-000000000001','SYNTH-ORG-A-001','30000000-0000-4000-8000-000000000001','TEST-GOV','TEST-DISTRICT','TEST-CAMP-A',4),
  ('40000000-0000-4000-8000-000000000002','SYNTH-ORG-B-001','30000000-0000-4000-8000-000000000002','TEST-GOV','TEST-DISTRICT','TEST-CAMP-B',3);
insert into jusoor_security_test.beneficiary_pii
  (id, beneficiary_id, head_name, phone, consent_given, whatsapp_number, whatsapp_consent)
values
  ('50000000-0000-4000-8000-000000000001','40000000-0000-4000-8000-000000000001','Synthetic Person A','0000000001',true,'0000000001',false),
  ('50000000-0000-4000-8000-000000000002','40000000-0000-4000-8000-000000000002','Synthetic Person B','0000000002',true,'0000000002',false);
comment on schema jusoor_security_test is 'Isolated synthetic-only RLS test fixture. Not production data. Not exposed through Data API.';
