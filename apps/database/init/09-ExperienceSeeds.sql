-- A separate import ledger. No candidate data or code is copied here.
CREATE TABLE IF NOT EXISTS evi_example_seed_audit (
    example_id bigint PRIMARY KEY REFERENCES evi_examples(id) ON DELETE CASCADE,
    source_url text NOT NULL,
    reviewer_model text NOT NULL,
    criteria jsonb NOT NULL,
    embedding_fingerprint text NOT NULL,
    vector_hash text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE evi_examples ADD COLUMN IF NOT EXISTS operation text NOT NULL DEFAULT 'general';
CREATE INDEX IF NOT EXISTS evi_example_lookup
    ON evi_examples(skill_tag,stack,operation) WHERE approved;
