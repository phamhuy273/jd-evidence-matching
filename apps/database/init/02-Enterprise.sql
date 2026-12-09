ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS level VARCHAR(20);
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS deadline DATE;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS status VARCHAR(32) NOT NULL DEFAULT 'APPROVED';
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS revision BIGINT NOT NULL DEFAULT 0;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS excluded_skills JSONB DEFAULT '[]'::jsonb;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS review_warnings JSONB;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS last_suggestion_key VARCHAR(64);
ALTER TABLE required_skills ADD COLUMN IF NOT EXISTS original_context VARCHAR(1000);
ALTER TABLE required_skills ADD COLUMN IF NOT EXISTS alternative_group TEXT;
CREATE TABLE IF NOT EXISTS jd_skill_suggestions (
    input_key VARCHAR(64) PRIMARY KEY,
    suggestion JSONB NOT NULL
);
ALTER TABLE repositories ADD COLUMN IF NOT EXISTS pipeline_version VARCHAR(80) NOT NULL DEFAULT 'legacy';
ALTER TABLE repositories ADD COLUMN IF NOT EXISTS evidence_tag_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE code_chunks ADD COLUMN IF NOT EXISTS evidence_tags TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE code_chunks ADD COLUMN IF NOT EXISTS embedding_cache_key TEXT;
CREATE INDEX IF NOT EXISTS idx_code_chunks_embedding_cache_key
    ON code_chunks (embedding_cache_key) WHERE embedding_cache_key IS NOT NULL;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS job_revision BIGINT NOT NULL DEFAULT 0;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS candidate_id UUID;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS assessment_version TEXT;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS snapshot_ids UUID[];

CREATE TABLE IF NOT EXISTS candidates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    jd_id UUID NOT NULL REFERENCES job_descriptions(id) ON DELETE CASCADE,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(254),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS candidate_repositories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    candidate_id UUID NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
    url VARCHAR(255) NOT NULL,
    requested_ref VARCHAR(40) NOT NULL DEFAULT 'HEAD',
    repo_id UUID REFERENCES repositories(id),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    task_id UUID,
    error TEXT,
    UNIQUE (candidate_id, url)
);

CREATE TABLE IF NOT EXISTS evidence_explanations (
    evaluation_id UUID NOT NULL REFERENCES evaluation_results(id) ON DELETE CASCADE,
    skill_index INTEGER NOT NULL,
    version VARCHAR(80) NOT NULL,
    explanation JSONB NOT NULL,
    PRIMARY KEY (evaluation_id, skill_index, version)
);

CREATE TABLE IF NOT EXISTS evidence_reviews (
    evaluation_id UUID NOT NULL REFERENCES evaluation_results(id) ON DELETE CASCADE,
    skill_index INTEGER NOT NULL,
    evidence_index INTEGER NOT NULL,
    relevance SMALLINT NOT NULL CHECK (relevance IN (1,2)),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (evaluation_id, skill_index, evidence_index)
);

CREATE INDEX IF NOT EXISTS idx_candidate_job ON candidates(jd_id);
CREATE INDEX IF NOT EXISTS idx_assessment_candidate_version
    ON evaluation_results(jd_id, candidate_id, job_revision, created_at DESC);
