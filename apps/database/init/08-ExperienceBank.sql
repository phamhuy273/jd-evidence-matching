-- NULL metadata quarantines legacy free-text examples without deleting them.
ALTER TABLE evi_examples
    ADD COLUMN IF NOT EXISTS skill_tag text,
    ADD COLUMN IF NOT EXISTS stack text,
    ADD COLUMN IF NOT EXISTS pattern_id text,
    ADD COLUMN IF NOT EXISTS quality_score smallint,
    ADD COLUMN IF NOT EXISTS reviewed_by_lead boolean NOT NULL DEFAULT false;
ALTER TABLE evi_examples DROP CONSTRAINT IF EXISTS evi_examples_skill_question_key;
CREATE UNIQUE INDEX IF NOT EXISTS evi_example_pattern ON evi_examples(skill_tag,stack,pattern_id);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='evi_examples'::regclass
                   AND conname='evi_example_quality') THEN
        ALTER TABLE evi_examples ADD CONSTRAINT evi_example_quality CHECK (
            (pattern_id IS NULL AND stack IS NULL AND skill_tag IS NULL)
            OR (pattern_id IS NOT NULL AND skill_tag IS NOT NULL AND skill_tag <> ''
                AND stack IS NOT NULL AND stack IN ('java-spring','node-ts','node-nest','node-express','python-fastapi','agnostic')
                AND (reviewed_by_lead OR coalesce(quality_score,0) BETWEEN 4 AND 5)));
    END IF;
END $$;
