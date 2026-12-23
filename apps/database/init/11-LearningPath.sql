-- A gap keeps a short evaluator note so that a later session can ask about it again.
ALTER TABLE evi_learning_observations
    ADD COLUMN IF NOT EXISTS focus_title text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS focus_note text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS conflict boolean NOT NULL DEFAULT false;
