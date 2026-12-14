-- ===================================================================
-- EVI INTERVIEW AGENT SCHEMA (Milestone E1)
-- Compatible with PostgreSQL 16 + pgvector 0.7+, idempotent for fresh & upgraded DBs.
-- Skill binding uses immutable revision snapshots (no FK to required_skills.id).
-- ===================================================================

CREATE TABLE IF NOT EXISTS interview_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    mode varchar(16) NOT NULL CHECK (mode IN ('EMPLOYER', 'STUDENT')),
    owner_user_id uuid NOT NULL REFERENCES users(id),
    organization_id uuid REFERENCES organizations(id),
    jd_id uuid NOT NULL REFERENCES job_descriptions(id),
    candidate_id uuid NOT NULL REFERENCES candidates(id),
    evaluation_id uuid REFERENCES evaluation_results(id),
    jd_revision bigint NOT NULL,
    snapshot_ids uuid[] NOT NULL,
    index_version text NOT NULL,
    assessment_version text NOT NULL,
    skills_snapshot jsonb NOT NULL DEFAULT '[]'::jsonb,
    selected_skill_keys text[] NOT NULL DEFAULT '{}',
    duration_minutes integer NOT NULL DEFAULT 10 CHECK (duration_minutes IN (5, 10, 15)),
    language varchar(12) NOT NULL DEFAULT 'vi' CHECK (language IN ('vi', 'en')),
    practice_mode varchar(16) NOT NULL DEFAULT 'INTERVIEW' CHECK (practice_mode IN ('INTERVIEW', 'GUIDED', 'MOCK')),
    allow_partial boolean NOT NULL DEFAULT false,
    idempotency_key varchar(120),
    request_hash varchar(64),
    status varchar(20) NOT NULL DEFAULT 'CREATED' CHECK (
        status IN ('CREATED', 'PREPARING', 'READY', 'ACTIVE', 'PARTIAL', 'COMPLETED', 'FAILED', 'CANCELLED', 'STALE', 'EXPIRED')
    ),
    version bigint NOT NULL DEFAULT 1,
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '24 hours'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    CONSTRAINT chk_interview_session_mode_scope CHECK (
        (mode = 'EMPLOYER' AND organization_id IS NOT NULL AND evaluation_id IS NOT NULL)
        OR (mode = 'STUDENT' AND organization_id IS NULL AND evaluation_id IS NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_interview_sessions_idempotency
    ON interview_sessions (mode, owner_user_id, candidate_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL AND deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_interview_sessions_owner
    ON interview_sessions (owner_user_id, mode, created_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_interview_sessions_candidate
    ON interview_sessions (candidate_id, mode, created_at DESC)
    WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS interview_turns (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    parent_turn_id uuid REFERENCES interview_turns(id),
    kind varchar(24) NOT NULL CHECK (
        kind IN ('PREPARE', 'FOLLOW_UP', 'ANSWER', 'HINT', 'SKIP', 'SWITCH_SKILL', 'CLARIFY', 'FINISH')
    ),
    status varchar(20) NOT NULL DEFAULT 'QUEUED' CHECK (
        status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')
    ),
    attempt integer NOT NULL DEFAULT 0,
    lease_until timestamptz,
    request_key varchar(120) NOT NULL,
    request_hash varchar(64) NOT NULL,
    payload_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    approved_question text,
    timing_json jsonb,
    token_usage jsonb,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    UNIQUE (session_id, request_key)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_interview_turns_active
    ON interview_turns (session_id)
    WHERE status IN ('QUEUED', 'RUNNING');

CREATE TABLE IF NOT EXISTS interview_sources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    source_key varchar(32) NOT NULL,
    repo_id uuid NOT NULL REFERENCES repositories(id),
    commit_sha varchar(40) NOT NULL,
    chunk_id uuid REFERENCES code_chunks(id),
    file_path varchar(500) NOT NULL,
    line_start integer NOT NULL CHECK (line_start >= 1),
    line_end integer NOT NULL CHECK (line_end >= line_start),
    content_hash varchar(64) NOT NULL,
    snippet text NOT NULL,
    origin varchar(32) NOT NULL CHECK (
        origin IN ('INITIAL_HIT', 'FIND_SYMBOL', 'READ_CONTEXT', 'SEARCH_CODE', 'FRAMEWORK_ANCHOR')
    ),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, source_key)
);

CREATE TABLE IF NOT EXISTS interview_turn_sources (
    turn_id uuid NOT NULL REFERENCES interview_turns(id) ON DELETE CASCADE,
    source_id uuid NOT NULL REFERENCES interview_sources(id) ON DELETE CASCADE,
    PRIMARY KEY (turn_id, source_id)
);

CREATE TABLE IF NOT EXISTS interview_cards (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    turn_id uuid REFERENCES interview_turns(id) ON DELETE SET NULL,
    skill_key varchar(64) NOT NULL,
    skill_name varchar(100) NOT NULL,
    question text NOT NULL,
    purpose text,
    evidence_level varchar(24) NOT NULL CHECK (evidence_level IN ('intent_match', 'technology_only', 'none')),
    source_keys text[] NOT NULL DEFAULT '{}',
    limitations text,
    minutes integer NOT NULL DEFAULT 3,
    display_order integer NOT NULL DEFAULT 0,
    pinned boolean NOT NULL DEFAULT false,
    skipped boolean NOT NULL DEFAULT false,
    approved_for_speech boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_interview_cards_session
    ON interview_cards (session_id, display_order, created_at);

CREATE TABLE IF NOT EXISTS interview_card_private_notes (
    card_id uuid PRIMARY KEY REFERENCES interview_cards(id) ON DELETE CASCADE,
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    listening_points jsonb NOT NULL DEFAULT '[]'::jsonb,
    follow_up_hint text,
    interviewer_note text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS interview_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    seq integer NOT NULL,
    turn_id uuid REFERENCES interview_turns(id) ON DELETE SET NULL,
    tool varchar(40) NOT NULL,
    status varchar(20) NOT NULL,
    result_count integer NOT NULL DEFAULT 0,
    elapsed_ms integer NOT NULL DEFAULT 0,
    reason_code varchar(64),
    source_keys text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, seq)
);

CREATE TABLE IF NOT EXISTS interview_commands (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    turn_id uuid NOT NULL REFERENCES interview_turns(id) ON DELETE CASCADE,
    attempt integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    heartbeat_at timestamptz,
    cancelled_at timestamptz,
    UNIQUE (turn_id, attempt)
);

CREATE INDEX IF NOT EXISTS idx_interview_commands_dispatch
    ON interview_commands (available_at)
    WHERE sent_at IS NULL AND cancelled_at IS NULL;

CREATE TABLE IF NOT EXISTS interview_consents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    actor_id uuid NOT NULL REFERENCES users(id),
    scope varchar(40) NOT NULL CHECK (scope IN ('MIC_TRANSCRIPTION', 'TTS_PLAYBACK', 'NOTE_STORAGE')),
    policy_version varchar(32) NOT NULL DEFAULT 'evi-voice-v1',
    granted_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_interview_consents_session_scope
    ON interview_consents (session_id, scope, granted_at DESC);

CREATE TABLE IF NOT EXISTS interview_audio_grants (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    card_id uuid NOT NULL REFERENCES interview_cards(id) ON DELETE CASCADE,
    playback_id varchar(64) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '15 minutes'),
    UNIQUE (session_id, playback_id)
);
