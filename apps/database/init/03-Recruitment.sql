
CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email varchar(254) NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role varchar(16) NOT NULL CHECK (role IN ('STUDENT','EMPLOYER')),
    active boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS organizations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name varchar(160) NOT NULL
);

CREATE TABLE IF NOT EXISTS organization_members (
    user_id uuid PRIMARY KEY REFERENCES users(id),
    organization_id uuid NOT NULL REFERENCES organizations(id)
);

CREATE TABLE IF NOT EXISTS student_profiles (
    user_id uuid PRIMARY KEY REFERENCES users(id),
    name varchar(150) NOT NULL,
    email varchar(254) NOT NULL,
    version bigint NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS profile_repositories (
    student_id uuid NOT NULL REFERENCES student_profiles(user_id) ON DELETE CASCADE,
    url varchar(255) NOT NULL,
    PRIMARY KEY (student_id,url)
);

CREATE TABLE IF NOT EXISTS cv_documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES student_profiles(user_id),
    file_name varchar(255) NOT NULL,
    sha256 varchar(64) NOT NULL,
    content bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES organizations(id);
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES users(id);
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS publication_status varchar(12) NOT NULL DEFAULT 'DRAFT';
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS published_at timestamptz;
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS location varchar(120);
ALTER TABLE job_descriptions ADD COLUMN IF NOT EXISTS work_mode varchar(20);
CREATE INDEX IF NOT EXISTS idx_openings ON job_descriptions(publication_status,deadline,published_at DESC);

ALTER TABLE candidates ADD COLUMN IF NOT EXISTS student_id uuid REFERENCES student_profiles(user_id);
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS source varchar(12) NOT NULL DEFAULT 'MANUAL';
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS applied_revision bigint;
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS cv_document_id uuid REFERENCES cv_documents(id);
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS status varchar(20) NOT NULL DEFAULT 'SUBMITTED';
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS idempotency_key varchar(120);
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS preview_id uuid;
CREATE UNIQUE INDEX IF NOT EXISTS idx_single_application ON candidates(jd_id,student_id) WHERE student_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_candidate_student ON candidates(student_id,created_at DESC);
CREATE INDEX IF NOT EXISTS idx_candidate_inbox ON candidates(jd_id,created_at DESC);
ALTER TABLE candidates DROP CONSTRAINT IF EXISTS candidates_jd_id_fkey;
ALTER TABLE candidates ADD CONSTRAINT candidates_jd_id_fkey FOREIGN KEY (jd_id) REFERENCES job_descriptions(id);

ALTER TABLE candidate_repositories ADD COLUMN IF NOT EXISTS resolved_at timestamptz;

CREATE TABLE IF NOT EXISTS application_previews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES student_profiles(user_id),
    job_id uuid NOT NULL REFERENCES job_descriptions(id) ON DELETE CASCADE,
    job_revision bigint NOT NULL,
    profile_version bigint NOT NULL,
    cv_id uuid REFERENCES cv_documents(id),
    snapshots jsonb NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS application_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    candidate_id uuid NOT NULL REFERENCES candidates(id),
    actor_id uuid NOT NULL REFERENCES users(id),
    from_status varchar(20),
    to_status varchar(20) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS task_outbox (
    id uuid PRIMARY KEY,
    repository_id uuid NOT NULL REFERENCES candidate_repositories(id),
    attempt integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    cancelled_at timestamptz,
    UNIQUE (repository_id)
);
CREATE INDEX IF NOT EXISTS idx_pending_outbox ON task_outbox(available_at)
    WHERE sent_at IS NULL AND cancelled_at IS NULL;

CREATE TABLE IF NOT EXISTS employer_tasks (
    task_id uuid PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES job_descriptions(id)
);
