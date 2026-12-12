-- Ephemeral PostgreSQL contract tests for 20261212_remote_registration_schema.sql.
DO $$
DECLARE
  v_case uuid;
  v_count integer;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='jusoor_v3') THEN
    RAISE EXCEPTION 'registration_schema_missing';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_roles
    WHERE rolname='jusoor_registration_service' AND rolcanlogin=false AND rolbypassrls=true
  ) THEN RAISE EXCEPTION 'registration_service_role_boundary_invalid'; END IF;

  IF has_schema_privilege('anon','jusoor_v3','USAGE')
     OR has_schema_privilege('authenticated','jusoor_v3','USAGE')
     OR has_schema_privilege('service_role','jusoor_v3','USAGE') THEN
    RAISE EXCEPTION 'browser_or_generic_service_role_has_schema_access';
  END IF;

  IF has_table_privilege('anon','jusoor_v3.registration_cases','SELECT')
     OR has_table_privilege('authenticated','jusoor_v3.registration_cases','SELECT')
     OR has_table_privilege('service_role','jusoor_v3.registration_cases','SELECT') THEN
    RAISE EXCEPTION 'browser_or_generic_service_role_has_table_access';
  END IF;

  SELECT count(*) INTO v_count
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='jusoor_v3' AND c.relkind='r'
    AND c.relrowsecurity AND c.relforcerowsecurity;
  IF v_count <> 5 THEN RAISE EXCEPTION 'rls_force_count_expected_5_got_%',v_count; END IF;

  IF NOT has_table_privilege('jusoor_registration_service','jusoor_v3.registration_cases','INSERT')
     OR NOT has_table_privilege('jusoor_registration_service','jusoor_v3.registration_events','INSERT')
     OR has_table_privilege('jusoor_registration_service','jusoor_v3.registration_events','UPDATE')
     OR has_table_privilege('jusoor_registration_service','jusoor_v3.registration_events','DELETE')
     OR has_table_privilege('jusoor_registration_service','jusoor_v3.registration_private_versions','UPDATE')
     OR has_table_privilege('jusoor_registration_service','jusoor_v3.registration_need_declarations','UPDATE')
     OR has_table_privilege('jusoor_registration_service','jusoor_v3.registration_need_declarations','DELETE') THEN
    RAISE EXCEPTION 'registration_service_grants_invalid';
  END IF;

  INSERT INTO jusoor_v3.registration_cases DEFAULT VALUES RETURNING id INTO v_case;
  INSERT INTO jusoor_v3.registration_private_versions
    (case_id,version_no,payload_ciphertext,phone_fingerprint,encryption_key_version)
  VALUES (v_case,1,decode(repeat('ab',32),'hex'),repeat('a',64),'test-key-v1');
  INSERT INTO jusoor_v3.registration_need_declarations(case_id,version_no,need_code)
    VALUES (v_case,1,'water'),(v_case,1,'food');
  INSERT INTO jusoor_v3.registration_events(case_id,event_type,actor_type,reason_code,evidence)
    VALUES (v_case,'submitted','applicant','synthetic_test',jsonb_build_object('source_fields',jsonb_build_array('household_count')));

  SELECT count(*) INTO v_count FROM jusoor_v3.registration_need_declarations WHERE case_id=v_case;
  IF v_count <> 2 THEN RAISE EXCEPTION 'need_declaration_insert_failed'; END IF;

  BEGIN
    UPDATE jusoor_v3.registration_events SET reason_code='rewritten' WHERE case_id=v_case;
    RAISE EXCEPTION 'append_only_event_update_was_not_blocked';
  EXCEPTION WHEN SQLSTATE '55000' THEN NULL;
  END;

  BEGIN
    DELETE FROM jusoor_v3.registration_private_versions WHERE case_id=v_case;
    RAISE EXCEPTION 'append_only_private_version_delete_was_not_blocked';
  EXCEPTION WHEN SQLSTATE '55000' THEN NULL;
  END;

  BEGIN
    UPDATE jusoor_v3.registration_need_declarations SET need_code='health' WHERE case_id=v_case;
    RAISE EXCEPTION 'append_only_need_update_was_not_blocked';
  EXCEPTION WHEN SQLSTATE '55000' THEN NULL;
  END;

  RAISE NOTICE 'remote_registration_schema_contract_ok';
END $$;
