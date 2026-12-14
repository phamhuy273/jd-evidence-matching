ALTER TABLE candidate_repositories ADD COLUMN IF NOT EXISTS heartbeat_at timestamptz;
ALTER TABLE candidate_repositories ADD COLUMN IF NOT EXISTS recovery_count integer NOT NULL DEFAULT 0;
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS status_version bigint NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id uuid NOT NULL REFERENCES candidates(id),
    job_revision bigint NOT NULL,
    assessment_version text NOT NULL,
    index_version text NOT NULL,
    snapshot_ids uuid[] NOT NULL,
    partial boolean NOT NULL,
    status text NOT NULL DEFAULT 'QUEUED' CHECK (status IN
        ('QUEUED','RUNNING','SUCCEEDED','FAILED','STALE','CANCELLED')),
    progress integer NOT NULL DEFAULT 0,
    attempt integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    heartbeat_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    evaluation_id uuid REFERENCES evaluation_results(id),
    error_code text
);
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS batch_id uuid;
CREATE INDEX IF NOT EXISTS evaluation_batches ON evaluation_runs(batch_id) WHERE batch_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS evaluation_active ON evaluation_runs(candidate_id)
    WHERE status IN ('QUEUED','RUNNING');
CREATE INDEX IF NOT EXISTS evaluation_history ON evaluation_runs(candidate_id,created_at DESC);
CREATE INDEX IF NOT EXISTS evaluation_dispatch ON evaluation_runs(available_at)
    WHERE status IN ('QUEUED','RUNNING');
