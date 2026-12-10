-- Disposable PostgreSQL integration setup for channel-link challenge adapter.
\set ON_ERROR_STOP on
\ir identity_store_postgres.sql
\ir ../../../../supabase/drafts/20261209_channel_link_challenges.sql

DO $grants$
BEGIN
  IF NOT has_table_privilege('anon', 'public.channel_link_challenges', 'SELECT')
     AND NOT has_table_privilege('anon', 'public.channel_link_challenges', 'INSERT')
     AND NOT has_table_privilege('authenticated', 'public.channel_link_challenges', 'SELECT')
     AND NOT has_table_privilege('authenticated', 'public.channel_link_challenges', 'UPDATE')
     AND has_table_privilege('jusoor_identity_writer', 'public.channel_link_challenges', 'SELECT')
     AND has_table_privilege('jusoor_identity_writer', 'public.channel_link_challenges', 'INSERT')
     AND has_table_privilege('jusoor_identity_writer', 'public.channel_link_challenges', 'UPDATE')
     AND NOT has_table_privilege('jusoor_identity_writer', 'public.channel_link_challenges', 'DELETE')
  THEN
    NULL;
  ELSE
    RAISE EXCEPTION 'channel challenge grants are not least-privilege';
  END IF;
END
$grants$;
