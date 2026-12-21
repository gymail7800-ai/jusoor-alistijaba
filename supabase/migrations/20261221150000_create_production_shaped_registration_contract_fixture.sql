-- Isolated test-only schema mirroring production beneficiary registration tables.
-- Never apply this migration to production. It intentionally creates a private schema.
create schema if not exists jusoor_registration_contract_test;
revoke all on schema jusoor_registration_contract_test from public, anon, authenticated;
grant usage on schema jusoor_registration_contract_test to service_role;

create table if not exists jusoor_registration_contract_test.beneficiaries (
 id uuid primary key default gen_random_uuid(),
 ref_code text not null unique,
 gov text not null,
 district text not null,
 camp text,
 family_size integer not null default 1,
 vulnerability_tag text,
 status text not null default 'active',
 duplicate_flag boolean not null default false,
 duplicate_of uuid,
 review_note text,
 registered_by text,
 created_at timestamptz not null default now(),
 males_count integer not null default 0,
 females_count integer not null default 0,
 children_under5 integer not null default 0,
 housing_type text default 'خيمة',
 priority_level text default 'متوسطة',
 constraint beneficiaries_duplicate_of_fkey
   foreign key (duplicate_of)
   references jusoor_registration_contract_test.beneficiaries(id)
   on delete set null
);

create table if not exists jusoor_registration_contract_test.beneficiary_pii (
 id uuid primary key default gen_random_uuid(),
 beneficiary_id uuid not null unique
   references jusoor_registration_contract_test.beneficiaries(id)
   on delete cascade,
 head_name text not null,
 phone text,
 national_id_hash text,
 consent_given boolean not null default false,
 created_at timestamptz not null default now(),
 whatsapp_number text,
 whatsapp_consent boolean not null default true
);

alter table jusoor_registration_contract_test.beneficiaries enable row level security;
alter table jusoor_registration_contract_test.beneficiary_pii enable row level security;
revoke all on all tables in schema jusoor_registration_contract_test from public, anon, authenticated;
grant all on all tables in schema jusoor_registration_contract_test to service_role;
revoke all on all sequences in schema jusoor_registration_contract_test from public, anon, authenticated;
grant all on all sequences in schema jusoor_registration_contract_test to service_role;
