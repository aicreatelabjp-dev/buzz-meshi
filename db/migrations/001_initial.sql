-- BUZZ MESHI データベーススキーマ v1（PostgreSQL）

CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    raw_data JSONB,
    score REAL,
    score_breakdown JSONB,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS recipes (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    title_ja TEXT NOT NULL,
    ingredients JSONB NOT NULL DEFAULT '[]',
    steps JSONB NOT NULL DEFAULT '[]',
    cooking_time INTEGER,
    cost_estimate INTEGER,
    difficulty TEXT,
    buzz_score JSONB,
    buzz_rank TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS articles (
    id TEXT PRIMARY KEY,
    recipe_id TEXT NOT NULL REFERENCES recipes(id),
    writer TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    meta_description TEXT,
    tags JSONB DEFAULT '[]',
    image_urls JSONB DEFAULT '[]',
    wp_post_id INTEGER,
    status TEXT NOT NULL DEFAULT 'draft',
    discord_message_id TEXT,
    queued_at TIMESTAMPTZ,
    rejection_reason TEXT,
    persona_qa_score REAL,
    persona_qa_attempts INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status);
CREATE INDEX IF NOT EXISTS idx_candidates_score  ON candidates(score DESC);
CREATE INDEX IF NOT EXISTS idx_articles_status   ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_queued   ON articles(queued_at);
