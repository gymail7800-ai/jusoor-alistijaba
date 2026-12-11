-- DRAFT ONLY: do not apply until the development project, DB role, and
-- security design are explicitly reviewed and approved.
-- Phase-1 constraint: at most one active tenant membership per Supabase user.
-- The API connection must use a dedicated role with NO BYPASSRLS and SELECT only.

create table if not exists public.jusoor_memberships (
    user_id uuid not null references auth.users(id) on delete cascade,
    tenant_id uuid not null,
    role text not null check (role in ('case_worker', 'reviewer', 'supervisor', 'auditor')),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (user_id, tenant_id)
);

create unique index if not exists jusoor_memberships_one_active_per_user
    on public.jusoor_memberships (user_id)
    where active is true;

alter table public.jusoor_memberships enable row level security;
alter table public.jusoor_memberships force row level security;

-- Create a non-login group role idempotently. Provision a separate login role
-- out-of-band, then grant membership in this group to that login role.
-- Neither role may own the table or have BYPASSRLS; the login must have no
-- other inherited privileges. The API connection must remain server-side.
do $
begin
    if not exists (select 1 from pg_roles where rolname = 'jusoor_membership_reader') then
        create role jusoor_membership_reader
            nologin nosuperuser nocreatedb nocreaterole noinherit noreplication nobypassrls;
    end if;
end
$;

grant usage on schema public to jusoor_membership_reader;
grant select on public.jusoor_memberships to jusoor_membership_reader;

drop policy if exists jusoor_membership_reader_own_row
    on public.jusoor_memberships;
create policy jusoor_membership_reader_own_row
    on public.jusoor_memberships
    for select
    to jusoor_membership_reader
    using (user_id = auth.uid());

-- No INSERT/UPDATE/DELETE grants or policies are provided to the reader role.
-- Membership provisioning must be a separate, reviewed administrative workflow.

-- SECURITY BOUNDARY NOTE:
-- auth.uid() here reads the transaction-local request.jwt.claim.sub setting.
-- A direct database login can set that setting itself. Therefore this RLS
-- policy protects row scope against accidental/unscoped queries, but does NOT
-- authenticate the end user against a compromised API process or leaked DB
-- credential. Only the trusted API may hold the login credential, and it must
-- set this value exclusively from the sub of a JWT it has cryptographically
-- verified. Never expose this database login to browsers or end users.
