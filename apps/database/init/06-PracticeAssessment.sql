-- ===================================================================
-- EVI PRACTICE ASSESSMENT & ACTIVE CARD SCHEMA (Milestones E8.3 / E8.6)
-- Additive & idempotent for both fresh bootstrap and existing QA/prod DBs.
-- ===================================================================

ALTER TABLE interview_sessions
    ADD COLUMN IF NOT EXISTS active_card_id uuid REFERENCES interview_cards(id) ON DELETE SET NULL;

ALTER TABLE interview_cards
    ADD COLUMN IF NOT EXISTS parent_card_id uuid REFERENCES interview_cards(id) ON DELETE SET NULL;

ALTER TABLE interview_cards
    ADD COLUMN IF NOT EXISTS origin_turn_kind varchar(24);

ALTER TABLE interview_turns
    ADD COLUMN IF NOT EXISTS answered_card_id uuid REFERENCES interview_cards(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_interview_cards_parent
    ON interview_cards (parent_card_id)
    WHERE parent_card_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_interview_turns_answered_card
    ON interview_turns (session_id, answered_card_id)
    WHERE answered_card_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS practice_card_criteria (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    card_id uuid NOT NULL REFERENCES interview_cards(id) ON DELETE CASCADE,
    criteria_version varchar(32) NOT NULL DEFAULT 'e8.6-v1',
    question_kind varchar(24) NOT NULL,
    criteria_json jsonb NOT NULL,
    source_keys text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (card_id)
);

CREATE INDEX IF NOT EXISTS idx_practice_card_criteria_session
    ON practice_card_criteria (session_id, created_at);

CREATE TABLE IF NOT EXISTS practice_turn_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    answer_turn_id uuid NOT NULL REFERENCES interview_turns(id) ON DELETE CASCADE,
    answered_card_id uuid REFERENCES interview_cards(id) ON DELETE SET NULL,
    criteria_version varchar(32) NOT NULL DEFAULT 'e8.6-v1',
    evaluator_version varchar(32) NOT NULL DEFAULT 'e8.6-v1',
    review_status varchar(20) NOT NULL CHECK (review_status IN ('PENDING', 'READY', 'UNAVAILABLE')),
    review_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (answer_turn_id)
);

CREATE INDEX IF NOT EXISTS idx_practice_turn_reviews_session
    ON practice_turn_reviews (session_id, created_at);
