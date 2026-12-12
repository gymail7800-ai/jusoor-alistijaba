-- DRAFT ONLY: remote displaced-person registration schema.
-- Isolated namespace; do not apply to jusoor or jusoor-dev without a separate approval.
-- No real beneficiary data is included. Applicant PII must be application-encrypted
-- before insertion; only keyed HMAC fingerprints may be used for duplicate triage.
BEGIN;

CREATE SCHEMA IF NOT EXISTS jusoor_v3;

DO $roles$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='jusoor_registration_service') THEN
    CREATE ROLE jusoor_registration_service NOLOGIN BYPASSRLS;
  END IF;
END
$roles$;

CREATE TABLE IF NOT EXISTS jusoor_v3.registration_cases (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  public_ref text NOT NULL UNIQUE DEFAULT
    ('JRS-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 12))),
  status text NOT NULL DEFAULT 'received'
    CHECK (status IN ('received','completeness_review','awaiting_applicant_correction',
      'ready_for_assessment','assessment_in_progress','outcome_recorded',
      'possible_duplicate_review','appeal_open','withdrawn')),
  current_private_version integer NOT NULL DEFAULT 1 CHECK (current_private_version > 0),
  submitted_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- Encrypted application payload only: name, contact, household count, governorate,
-- district, optional description. Never store plaintext PII or encryption keys here.
CREATE TABLE IF NOT EXISTS jusoor_v3.registration_private_versions (
  case_id uuid NOT NULL REFERENCES jusoor_v3.registration_cases(id) ON DELETE RESTRICT,
  version_no integer NOT NULL CHECK (version_no > 0),
  payload_ciphertext bytea NOT NULL CHECK (octet_length(payload_ciphertext) >= 29),
  phone_fingerprint char(64) CHECK (
    phone_fingerprint IS NULL OR phone_fingerprint ~ '^[0-9a-f]{64}$'
  ),
  encryption_key_version text NOT NULL CHECK (length(encryption_key_version) BETWEEN 1 AND 40),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, version_no)
);

CREATE INDEX IF NOT EXISTS registration_private_phone_fingerprint_idx
  ON jusoor_v3.registration_private_versions(phone_fingerprint)
  WHERE phone_fingerprint IS NOT NULL;

CREATE TABLE IF NOT EXISTS jusoor_v3.registration_need_declarations (
  case_id uuid NOT NULL REFERENCES jusoor_v3.registration_cases(id) ON DELETE RESTRICT,
  version_no integer NOT NULL CHECK (version_no > 0),
  need_code text NOT NULL CHECK (need_code IN
    ('food','water','shelter','health','hygiene','clothing','education','other')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, version_no, need_code)
);

-- Append-only provenance log. evidence contains field codes/reason codes only,
-- never applicant-entered free text or contact details.
CREATE TABLE IF NOT EXISTS jusoor_v3.registration_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id uuid NOT NULL REFERENCES jusoor_v3.registration_cases(id) ON DELETE RESTRICT,
  event_type text NOT NULL CHECK (event_type IN
    ('submitted','completeness_checked','correction_requested','correction_received',
     'duplicate_signal_created','needs_classified','assessment_started',
     'outcome_recorded','appeal_submitted','status_changed','withdrawn')),
  actor_type text NOT NULL CHECK (actor_type IN ('applicant','system','agent','reviewer')),
  actor_ref text CHECK (actor_ref IS NULL OR length(actor_ref) <= 120),
  policy_version text CHECK (policy_version IS NULL OR length(policy_version) <= 40),
  reason_code text CHECK (reason_code IS NULL OR reason_code ~ '^[a-z0-9_]{1,64}$'),
  evidence jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(evidence)='object'),
  occurred_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS jusoor_v3.registration_appeals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id uuid NOT NULL REFERENCES jusoor_v3.registration_cases(id) ON DELETE RESTRICT,
  appeal_type text NOT NULL CHECK (appeal_type IN
    ('correction','duplicate_challenge','outcome_appeal')),
  status text NOT NULL DEFAULT 'received'
    CHECK (status IN ('received','in_review','resolved','closed')),
  reason_ciphertext bytea NOT NULL CHECK (octet_length(reason_ciphertext) >= 29),
  created_at timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz
);

CREATE OR REPLACE FUNCTION jusoor_v3.reject_append_only_mutation()
RETURNS trigger LANGUAGE plpgsql AS $function$
BEGIN
  RAISE EXCEPTION 'append_only_record' USING ERRCODE='55000';
END
$function$;

DROP TRIGGER IF EXISTS registration_events_append_only ON jusoor_v3.registration_events;
CREATE TRIGGER registration_events_append_only
  BEFORE UPDATE OR DELETE ON jusoor_v3.registration_events
  FOR EACH ROW EXECUTE FUNCTION jusoor_v3.reject_append_only_mutation();

DROP TRIGGER IF EXISTS registration_private_versions_append_only ON jusoor_v3.registration_private_versions;
CREATE TRIGGER registration_private_versions_append_only
  BEFORE UPDATE OR DELETE ON jusoor_v3.registration_private_versions
  FOR EACH ROW EXECUTE FUNCTION jusoor_v3.reject_append_only_mutation();

DROP TRIGGER IF EXISTS registration_need_declarations_append_only ON jusoor_v3.registration_need_declarations;
CREATE TRIGGER registration_need_declarations_append_only
  BEFORE UPDATE OR DELETE ON jusoor_v3.registration_need_declarations
  FOR EACH ROW EXECUTE FUNCTION jusoor_v3.reject_append_only_mutation();

ALTER TABLE jusoor_v3.registration_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_cases FORCE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_private_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_private_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_need_declarations ENABLE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_need_declarations FORCE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_events FORCE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_appeals ENABLE ROW LEVEL SECURITY;
ALTER TABLE jusoor_v3.registration_appeals FORCE ROW LEVEL SECURITY;

REVOKE ALL ON SCHEMA jusoor_v3 FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA jusoor_v3 FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA jusoor_v3 FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA jusoor_v3 FROM PUBLIC, anon, authenticated, service_role;

GRANT USAGE ON SCHEMA jusoor_v3 TO jusoor_registration_service;
GRANT SELECT, INSERT, UPDATE ON jusoor_v3.registration_cases TO jusoor_registration_service;
GRANT SELECT, INSERT ON jusoor_v3.registration_private_versions TO jusoor_registration_service;
GRANT SELECT, INSERT ON jusoor_v3.registration_need_declarations TO jusoor_registration_service;
GRANT SELECT, INSERT ON jusoor_v3.registration_events TO jusoor_registration_service;
GRANT SELECT, INSERT, UPDATE ON jusoor_v3.registration_appeals TO jusoor_registration_service;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA jusoor_v3 TO jusoor_registration_service;

COMMENT ON SCHEMA jusoor_v3 IS
  'Isolated remote registration domain. Not exposed to browser roles or PostgREST by default.';
COMMENT ON TABLE jusoor_v3.registration_private_versions IS
  'Append-only encrypted applicant payload versions. Application-layer authenticated encryption required.';
COMMENT ON COLUMN jusoor_v3.registration_private_versions.phone_fingerprint IS
  'Keyed HMAC-SHA256 for duplicate triage only; never a standalone fraud or rejection signal.';
COMMENT ON TABLE jusoor_v3.registration_events IS
  'Append-only event provenance. Do not put applicant PII or free-text messages in evidence.';

COMMIT;
