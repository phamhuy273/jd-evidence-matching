-- Owner is derived from the session. Store references, never a copy of the conversation.
CREATE TABLE IF NOT EXISTS evi_learning_preferences (
    owner_user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS evi_learning_observations (
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    skill_id text NOT NULL,
    concept_id text NOT NULL DEFAULT '',
    scope_kind text GENERATED ALWAYS AS
        (CASE WHEN concept_id='' THEN 'skill' ELSE 'concept' END) STORED,
    level text NOT NULL CHECK (level IN ('UNDERSTOOD','PARTIAL','MISCONCEPTION')),
    support text NOT NULL CHECK (support IN ('UNKNOWN','INDEPENDENT','GUIDED_HINT','SELF_CORRECTED')),
    needs_independent_retry boolean NOT NULL,
    evidence_kind text NOT NULL CHECK (evidence_kind IN ('practice','theory')),
    source_keys text[] NOT NULL DEFAULT '{}',
    source_fingerprints text[] NOT NULL DEFAULT '{}',
    operation text NOT NULL DEFAULT 'unknown',
    transferred boolean NOT NULL DEFAULT false,
    turn_ref text NOT NULL,
    evaluator_version text NOT NULL,
    assessed_at timestamptz NOT NULL DEFAULT now(),
    excluded_at timestamptz,
    PRIMARY KEY(session_id,skill_id,concept_id),
    CHECK (NOT transferred OR (level='UNDERSTOOD' AND support='INDEPENDENT'
           AND concept_id<>'' AND evidence_kind='practice' AND NOT needs_independent_retry))
);
CREATE INDEX IF NOT EXISTS evi_learning_history ON evi_learning_observations(skill_id,concept_id,assessed_at DESC)
    WHERE excluded_at IS NULL;

-- Keep the migration's schema even when the deleting connection has a different search path.
CREATE OR REPLACE FUNCTION purge_evi_dialogue() RETURNS trigger LANGUAGE plpgsql
SET search_path FROM CURRENT AS $$
BEGIN
  DELETE FROM evi_native_tickets WHERE session_id=NEW.id;
  DELETE FROM evi_dialogue WHERE session_id=NEW.id;
  DELETE FROM interview_memory WHERE session_id=NEW.id;
  DELETE FROM evi_learning_observations WHERE session_id=NEW.id;
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER purge_evi_on_delete AFTER UPDATE OF deleted_at ON interview_sessions
  FOR EACH ROW WHEN (NEW.deleted_at IS NOT NULL) EXECUTE FUNCTION purge_evi_dialogue();
