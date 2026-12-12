# Launch Preflight SQL — Isolated CI Test

**Scope:** syntax/execution verification of the read-only catalog preflight only.

## What the workflow does

The workflow `.github/workflows/validate-launch-preflight-postgres.yml` starts a disposable PostgreSQL 16 service inside GitHub Actions. It creates synthetic roles (`anon`, `authenticated`, `service_role`), a synthetic Storage metadata table, one RLS-enabled fixture table with a deliberately broad anonymous SELECT policy, a SECURITY DEFINER fixture function, and a trigger.

It then executes `supabase/drafts/20261210_readonly_launch_preflight.sql` and asserts that the output contains the synthetic table, policy, function, trigger, and bucket markers.

## What a green run proves

- The preflight SQL parses and executes against this PostgreSQL 16 fixture.
- The catalog queries surface the deliberately planted synthetic RLS, SECURITY DEFINER, trigger, and Storage metadata markers.

## What a green run does NOT prove

- It is not a full Supabase Auth/Storage environment.
- It does not inspect or validate the live Jusoor Supabase project.
- It does not prove the actual project's policies, grants, functions, triggers, backups, Auth settings, or deployment readiness.
- It does not validate beneficiary access or any real user data.

## Safety boundary

- The workflow uses only a disposable GitHub Actions PostgreSQL service and synthetic records.
- No Supabase URL, key, database password, GitHub secret, or production credential is required.
- The workflow has read-only repository permission.
- The fixture must never be executed against a Supabase project or production database.
- The preflight remains metadata-only and should first be reviewed against a separately approved isolated Supabase environment when one exists.

**Release decision remains NO-GO until the full production launch gates are evidenced and explicitly approved.**
