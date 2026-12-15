CREATE TABLE IF NOT EXISTS evi_native_tickets (
  session_id uuid PRIMARY KEY REFERENCES interview_sessions ON DELETE CASCADE,
  token uuid UNIQUE NOT NULL, owner_id uuid NOT NULL, card_id uuid NOT NULL,
  version bigint NOT NULL, expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS evi_dialogue (
  id bigserial PRIMARY KEY, session_id uuid REFERENCES interview_sessions ON DELETE CASCADE NOT NULL,
  role text NOT NULL CHECK(role IN ('student','evi','tool','interrupt')),
  body text NOT NULL, created_at timestamptz DEFAULT now()
);
ALTER TABLE interview_sessions ADD COLUMN IF NOT EXISTS native_started_at timestamptz;
ALTER TABLE interview_cards ADD COLUMN IF NOT EXISTS practice_keys text[] NOT NULL DEFAULT '{}';
ALTER TABLE evi_dialogue ADD COLUMN IF NOT EXISTS turn_meta jsonb;
CREATE INDEX IF NOT EXISTS evi_dialogue_session ON evi_dialogue(session_id,id);
CREATE TABLE IF NOT EXISTS interview_memory (
  session_id uuid REFERENCES interview_sessions ON DELETE CASCADE,
  skill text NOT NULL, status text NOT NULL, topic text NOT NULL,
  PRIMARY KEY(session_id,skill)
);
-- Only independently reviewed, anonymous examples may be promoted by a curator.
CREATE TABLE IF NOT EXISTS evi_examples (
  id bigserial PRIMARY KEY, skill text NOT NULL, question text NOT NULL,
  embedding vector(1024) NOT NULL, approved boolean NOT NULL DEFAULT false,
  UNIQUE(skill,question)
);
CREATE OR REPLACE FUNCTION purge_evi_dialogue() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM evi_native_tickets WHERE session_id=NEW.id;
  DELETE FROM evi_dialogue WHERE session_id=NEW.id;
  DELETE FROM interview_memory WHERE session_id=NEW.id;
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER purge_evi_on_delete AFTER UPDATE OF deleted_at ON interview_sessions
  FOR EACH ROW WHEN (NEW.deleted_at IS NOT NULL) EXECUTE FUNCTION purge_evi_dialogue();
