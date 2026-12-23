-- Draft Phase 2 Schema for Displaced Persons Remote Registration Portal
-- DO NOT apply to production until security and RLS review passes.

create extension if not exists pgcrypto;

create table if not exists public.registration_requests (
  id uuid primary key default gen_random_uuid(),
  tracking_code text unique not null,
  tracking_pin_hash text not null,
  governorate text not null,
  district text,
  camp text not null,
  housing_type text,
  priority_level text default 'normal',
  status text not null default 'submitted'
    check (status in ('submitted', 'under_review', 'needs_info', 'approved', 'rejected')),
  duplicate_flag boolean not null default false,
  assigned_reviewer_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.request_pii (
  request_id uuid primary key references public.registration_requests(id) on delete cascade,
  head_name text not null,
  phone_or_whatsapp text not null,
  notes text,
  consent_given boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.family_members (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.registration_requests(id) on delete cascade,
  relation text not null,
  age_group text not null,
  special_need boolean not null default false
);

create table if not exists public.request_needs (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.registration_requests(id) on delete cascade,
  category text not null,
  urgency text not null default 'normal',
  details text
);

create table if not exists public.request_messages (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.registration_requests(id) on delete cascade,
  sender_role text not null check (sender_role in ('applicant', 'staff')),
  message_text text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.request_audit_log (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.registration_requests(id) on delete cascade,
  actor_id uuid,
  old_status text,
  new_status text not null,
  note text,
  created_at timestamptz not null default now()
);

alter table public.registration_requests enable row level security;
alter table public.request_pii enable row level security;
alter table public.family_members enable row level security;
alter table public.request_needs enable row level security;
alter table public.request_messages enable row level security;
alter table public.request_audit_log enable row level security;

CREATE OR REPLACE FUNCTION public.is_verified_portal_staff()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $
  SELECT EXISTS (
    SELECT 1
    FROM public.app_users u
    WHERE (
      u.id = auth.uid()
      OR (to_jsonb(u)->>'auth_user_id') = auth.uid()::text
      OR (to_jsonb(u)->>'auth_uid') = auth.uid()::text
    )
    AND u.role IN ('admin', 'reviewer')
    AND (
      lower(coalesce(to_jsonb(u)->>'verified', to_jsonb(u)->>'is_verified', 'false')) = 'true'
      OR (
        lower(coalesce(to_jsonb(u)->>'is_active', 'false')) = 'true'
        AND coalesce(to_jsonb(u)->>'status', '') = 'active'
      )
    )
  );
$$;

drop policy if exists staff_read_requests on public.registration_requests;
create policy staff_read_requests on public.registration_requests
  for select to authenticated using (public.is_verified_portal_staff());

drop policy if exists staff_read_pii on public.request_pii;
create policy staff_read_pii on public.request_pii
  for select to authenticated using (public.is_verified_portal_staff());

drop policy if exists staff_read_members on public.family_members;
create policy staff_read_members on public.family_members
  for select to authenticated using (public.is_verified_portal_staff());

drop policy if exists staff_read_needs on public.request_needs;
create policy staff_read_needs on public.request_needs
  for select to authenticated using (public.is_verified_portal_staff());

drop policy if exists staff_read_messages on public.request_messages;
create policy staff_read_messages on public.request_messages
  for select to authenticated using (public.is_verified_portal_staff());

drop policy if exists staff_read_audit on public.request_audit_log;
create policy staff_read_audit on public.request_audit_log
  for select to authenticated using (public.is_verified_portal_staff());

create or replace function public.submit_displaced_request(
  p_head_name text,
  p_phone text,
  p_governorate text,
  p_district text,
  p_camp text,
  p_housing_type text,
  p_priority_level text,
  p_notes text,
  p_consent boolean,
  p_members jsonb default '[]'::jsonb,
  p_needs jsonb default '[]'::jsonb
)
returns jsonb
language plpgsql
security definer
set search_path = public, extensions
as $$
declare
  v_req_id uuid;
  v_code text;
  v_pin text;
begin
  if not coalesce(p_consent, false) then
    raise exception 'Informed consent is required';
  end if;

  if length(trim(coalesce(p_head_name, ''))) not between 2 and 120
     or length(trim(coalesce(p_phone, ''))) not between 7 and 32
     or length(trim(coalesce(p_governorate, ''))) not between 2 and 80
     or length(trim(coalesce(p_camp, ''))) not between 1 and 120
     or length(coalesce(p_district, '')) > 120
     or length(coalesce(p_housing_type, '')) > 80
     or length(coalesce(p_notes, '')) > 2000 then
    raise exception 'One or more registration fields are invalid';
  end if;

  if jsonb_typeof(coalesce(p_members, '[]'::jsonb)) <> 'array'
     or jsonb_typeof(coalesce(p_needs, '[]'::jsonb)) <> 'array' then
    raise exception 'Members and needs must be arrays';
  end if;
  if jsonb_array_length(coalesce(p_members, '[]'::jsonb)) > 30
     or jsonb_array_length(coalesce(p_needs, '[]'::jsonb)) > 20 then
    raise exception 'Too many member or need entries';
  end if;

  -- Generate both public identifiers with pgcrypto, not PostgreSQL random().
  v_code := 'JSR-' || upper(encode(extensions.gen_random_bytes(8), 'hex'));
  v_pin := upper(encode(extensions.gen_random_bytes(8), 'hex'));

  insert into public.registration_requests (
    tracking_code, tracking_pin_hash, governorate, district, camp, housing_type, priority_level, status
  ) values (
    v_code, extensions.crypt(v_pin, extensions.gen_salt('bf')), p_governorate, p_district, p_camp, p_housing_type, coalesce(p_priority_level, 'normal'), 'submitted'
  )
  returning id into v_req_id;

  insert into public.request_pii (request_id, head_name, phone_or_whatsapp, notes, consent_given)
  values (v_req_id, p_head_name, p_phone, p_notes, true);

  insert into public.family_members (request_id, relation, age_group, special_need)
  select v_req_id, coalesce(m->>'relation', 'member'), coalesce(m->>'age_group', 'adult'), coalesce((m->>'special_need')::boolean, false)
  from jsonb_array_elements(coalesce(p_members, '[]'::jsonb)) as m;

  insert into public.request_needs (request_id, category, urgency, details)
  select v_req_id, coalesce(n->>'category', 'other'), coalesce(n->>'urgency', 'normal'), n->>'details'
  from jsonb_array_elements(coalesce(p_needs, '[]'::jsonb)) as n;

  insert into public.request_audit_log (request_id, actor_id, old_status, new_status, note)
  values (v_req_id, null, null, 'submitted', 'Initial remote portal submission');

  return jsonb_build_object('tracking_code', v_code, 'pin', v_pin, 'status', 'submitted');
end;
$$;

create or replace function public.track_displaced_request(
  p_tracking_code text,
  p_pin text
)
returns jsonb
language plpgsql
security definer
set search_path = public, extensions
as $$
declare
  v_req public.registration_requests%rowtype;
  v_msgs jsonb;
begin
  select * into v_req
  from public.registration_requests
  where tracking_code = upper(trim(p_tracking_code));

  if not found or length(trim(coalesce(p_pin, ''))) <> 16
     or trim(p_pin) !~ '^[A-Fa-f0-9]{16} then
    return jsonb_build_object('found', false);
  end if;

  select coalesce(jsonb_agg(jsonb_build_object(
    'sender_role', sender_role,
    'message_text', message_text,
    'created_at', created_at
  ) order by created_at asc), '[]'::jsonb)
  into v_msgs
  from public.request_messages
  where request_id = v_req.id;

  return jsonb_build_object(
    'found', true,
    'tracking_code', v_req.tracking_code,
    'status', v_req.status,
    'governorate', v_req.governorate,
    'camp', v_req.camp,
    'updated_at', v_req.updated_at,
    'messages', v_msgs
  );
end;
$$;
create or replace function public.reply_displaced_request(
  p_tracking_code text,
  p_pin text,
  p_message text
)
returns jsonb
language plpgsql
security definer
set search_path = public, extensions
as $$
declare
  v_req public.registration_requests%rowtype;
begin
  if p_message is null or length(trim(p_message)) = 0 or length(trim(p_message)) > 2000 then
    raise exception 'Message must contain between 1 and 2000 characters';
  end if;

  select * into v_req
  from public.registration_requests
  where tracking_code = upper(trim(p_tracking_code));

  if not found or v_req.tracking_pin_hash <> crypt(trim(p_pin), v_req.tracking_pin_hash) then
    return jsonb_build_object('ok', false, 'error', 'Invalid tracking code or PIN');
  end if;

  insert into public.request_messages (request_id, sender_role, message_text)
  values (v_req.id, 'applicant', trim(p_message));

  update public.registration_requests
  set updated_at = now()
  where id = v_req.id;

  return jsonb_build_object('ok', true);
end;
$$;

create or replace function public.staff_review_displaced_request(
  p_request_id uuid,
  p_new_status text,
  p_note text default null
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_old_status text;
begin
  if not public.is_verified_portal_staff() then
    raise exception 'Unauthorized staff reviewer';
  end if;
  if p_new_status not in ('submitted', 'under_review', 'needs_info', 'approved', 'rejected') then
    raise exception 'Invalid request status';
  end if;
  if length(coalesce(p_note, '')) > 2000 then
    raise exception 'Review note is too long';
  end if;

  select status into v_old_status from public.registration_requests where id = p_request_id;
  if not found then
    raise exception 'Request not found';
  end if;

  update public.registration_requests
  set status = p_new_status, assigned_reviewer_id = auth.uid(), updated_at = now()
  where id = p_request_id;

  insert into public.request_audit_log (request_id, actor_id, old_status, new_status, note)
  values (p_request_id, auth.uid(), v_old_status, p_new_status, p_note);

  if p_note is not null and length(trim(p_note)) > 0 and p_new_status = 'needs_info' then
    insert into public.request_messages (request_id, sender_role, message_text)
    values (p_request_id, 'staff', trim(p_note));
  end if;

  return jsonb_build_object('ok', true, 'old_status', v_old_status, 'new_status', p_new_status);
end;
$$;

revoke all on function public.is_verified_portal_staff() from public, anon;
grant execute on function public.is_verified_portal_staff() to authenticated;

-- Authenticated staff may query these tables only through the RLS policies above.
-- Applicants use the narrowly scoped RPCs; anonymous clients get no table access.
grant select on public.registration_requests, public.request_pii,
  public.family_members, public.request_needs, public.request_messages,
  public.request_audit_log to authenticated;

revoke all on function public.submit_displaced_request(text,text,text,text,text,text,text,text,boolean,jsonb,jsonb) from public;
grant execute on function public.submit_displaced_request(text,text,text,text,text,text,text,text,boolean,jsonb,jsonb) to anon, authenticated;

revoke all on function public.track_displaced_request(text,text) from public;
grant execute on function public.track_displaced_request(text,text) to anon, authenticated;
revoke all on function public.reply_displaced_request(text,text,text) from public;
grant execute on function public.reply_displaced_request(text,text,text) to anon, authenticated;

revoke all on function public.staff_review_displaced_request(uuid,text,text) from public;
grant execute on function public.staff_review_displaced_request(uuid,text,text) to authenticated;

     or v_req.tracking_pin_hash <> extensions.crypt(upper(trim(p_pin)), v_req.tracking_pin_hash) then
    return jsonb_build_object('found', false);
  end if;

  select coalesce(jsonb_agg(jsonb_build_object(
    'sender_role', sender_role,
    'message_text', message_text,
    'created_at', created_at
  ) order by created_at asc), '[]'::jsonb)
  into v_msgs
  from public.request_messages
  where request_id = v_req.id;

  return jsonb_build_object(
    'found', true,
    'tracking_code', v_req.tracking_code,
    'status', v_req.status,
    'governorate', v_req.governorate,
    'camp', v_req.camp,
    'updated_at', v_req.updated_at,
    'messages', v_msgs
  );
end;
$$;
create or replace function public.reply_displaced_request(
  p_tracking_code text,
  p_pin text,
  p_message text
)
returns jsonb
language plpgsql
security definer
set search_path = public, extensions
as $$
declare
  v_req public.registration_requests%rowtype;
begin
  if p_message is null or length(trim(p_message)) = 0 then
    raise exception 'Message cannot be empty';
  end if;

  select * into v_req
  from public.registration_requests
  where tracking_code = upper(trim(p_tracking_code));

  if not found or v_req.tracking_pin_hash <> crypt(trim(p_pin), v_req.tracking_pin_hash) then
    return jsonb_build_object('ok', false, 'error', 'Invalid tracking code or PIN');
  end if;

  insert into public.request_messages (request_id, sender_role, message_text)
  values (v_req.id, 'applicant', trim(p_message));

  update public.registration_requests
  set updated_at = now()
  where id = v_req.id;

  return jsonb_build_object('ok', true);
end;
$$;

create or replace function public.staff_review_displaced_request(
  p_request_id uuid,
  p_new_status text,
  p_note text default null
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_old_status text;
begin
  if not public.is_verified_portal_staff() then
    raise exception 'Unauthorized staff reviewer';
  end if;

  select status into v_old_status from public.registration_requests where id = p_request_id;
  if not found then
    raise exception 'Request not found';
  end if;

  update public.registration_requests
  set status = p_new_status, assigned_reviewer_id = auth.uid(), updated_at = now()
  where id = p_request_id;

  insert into public.request_audit_log (request_id, actor_id, old_status, new_status, note)
  values (p_request_id, auth.uid(), v_old_status, p_new_status, p_note);

  if p_note is not null and length(trim(p_note)) > 0 and p_new_status = 'needs_info' then
    insert into public.request_messages (request_id, sender_role, message_text)
    values (p_request_id, 'staff', trim(p_note));
  end if;

  return jsonb_build_object('ok', true, 'old_status', v_old_status, 'new_status', p_new_status);
end;
$$;

revoke all on function public.submit_displaced_request(text,text,text,text,text,text,text,text,boolean,jsonb,jsonb) from public;
grant execute on function public.submit_displaced_request(text,text,text,text,text,text,text,text,boolean,jsonb,jsonb) to anon, authenticated;

revoke all on function public.track_displaced_request(text,text) from public;
grant execute on function public.track_displaced_request(text,text) to anon, authenticated;
revoke all on function public.reply_displaced_request(text,text,text) from public;
grant execute on function public.reply_displaced_request(text,text,text) to anon, authenticated;

revoke all on function public.staff_review_displaced_request(uuid,text,text) from public;
grant execute on function public.staff_review_displaced_request(uuid,text,text) to authenticated;
