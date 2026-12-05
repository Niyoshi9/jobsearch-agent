CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS companies (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    website     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS jobs (
    id            BIGSERIAL PRIMARY KEY,
    source        TEXT NOT NULL,              -- e.g. 'remotive', 'greenhouse:stripe'
    external_id   TEXT NOT NULL,
    company_id    BIGINT REFERENCES companies(id),
    title         TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    location      TEXT NOT NULL DEFAULT '',
    remote        BOOLEAN NOT NULL DEFAULT FALSE,
    seniority     TEXT,                       -- intern | junior | senior | lead | NULL (unknown)
    skills        TEXT[] NOT NULL DEFAULT '{}',
    salary_min    INTEGER,                    -- annual, USD where known
    salary_max    INTEGER,
    url           TEXT,
    posted_at     TIMESTAMPTZ,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    content_hash  TEXT NOT NULL,              -- change detection => re-embed only changed jobs
    dedupe_key    TEXT NOT NULL,              -- company+title+location, catches cross-posted jobs
    embedding     vector(384),
    tsv           tsvector GENERATED ALWAYS AS (
                    setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
                    setweight(to_tsvector('english', coalesce(description, '')), 'B')
                  ) STORED,
    UNIQUE (source, external_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_tsv        ON jobs USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_jobs_embedding  ON jobs USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_jobs_skills     ON jobs USING GIN (skills);
CREATE INDEX IF NOT EXISTS idx_jobs_active     ON jobs (remote, seniority) WHERE is_active;
CREATE INDEX IF NOT EXISTS idx_jobs_company    ON jobs (company_id);
CREATE INDEX IF NOT EXISTS idx_jobs_dedupe     ON jobs (dedupe_key);
CREATE INDEX IF NOT EXISTS idx_jobs_last_seen  ON jobs (last_seen_at);

CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS user_preferences (
    user_id     TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    prefs       JSONB NOT NULL DEFAULT '{}',
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS conversations (
    id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id               BIGSERIAL PRIMARY KEY,
    conversation_id  TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content          TEXT NOT NULL,
    tool_calls       JSONB,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages (conversation_id, id);

CREATE TABLE IF NOT EXISTS saved_jobs (
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id      BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    saved_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, job_id)
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id          BIGSERIAL PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id      BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    event_type  TEXT NOT NULL CHECK (event_type IN ('impression', 'click', 'save', 'dismiss')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback_events (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_feedback_job  ON feedback_events (job_id);
