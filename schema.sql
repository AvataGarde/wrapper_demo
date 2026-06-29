CREATE TABLE IF NOT EXISTS queries (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    framing TEXT NOT NULL,
    text TEXT NOT NULL,
    prompt_version TEXT DEFAULT 'v1',
    query_embedding double precision[]
);

CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY,
    batch_name TEXT NOT NULL,
    week_start DATE,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    git_commit TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    id SERIAL PRIMARY KEY,
    batch_id TEXT REFERENCES batches(id),
    query_id TEXT NOT NULL REFERENCES queries(id),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    attempt_no INT NOT NULL,
    retrieval_mode TEXT NOT NULL DEFAULT 'web_search',
    source_visibility TEXT NOT NULL DEFAULT 'unknown',
    status TEXT NOT NULL DEFAULT 'ok',
    timestamp TIMESTAMPTZ NOT NULL,
    latency_ms INT,
    prompt_tokens INT,
    completion_tokens INT,
    total_cost DOUBLE PRECISION,
    error TEXT,
    provider_config_hash TEXT,
    UNIQUE (query_id, provider, attempt_no)
);

ALTER TABLE queries ADD COLUMN IF NOT EXISTS prompt_version TEXT DEFAULT 'v1';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS batch_id TEXT REFERENCES batches(id);
ALTER TABLE runs ADD COLUMN IF NOT EXISTS retrieval_mode TEXT NOT NULL DEFAULT 'web_search';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS source_visibility TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'ok';
ALTER TABLE runs ADD COLUMN IF NOT EXISTS provider_config_hash TEXT;

CREATE INDEX IF NOT EXISTS idx_runs_query_id ON runs(query_id);
CREATE INDEX IF NOT EXISTS idx_runs_provider ON runs(provider);
CREATE INDEX IF NOT EXISTS idx_runs_timestamp ON runs(timestamp);
CREATE INDEX IF NOT EXISTS idx_runs_batch_id ON runs(batch_id);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);

CREATE TABLE IF NOT EXISTS run_configs (
    run_id INT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    system_prompt_hash TEXT,
    system_prompt_text TEXT,
    provider_settings_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    wrapper_version TEXT,
    api_version TEXT,
    code_commit TEXT
);

CREATE TABLE IF NOT EXISTS raw_responses (
    run_id INT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS answers (
    run_id INT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    answer TEXT,
    source_selection_justification TEXT,
    location TEXT,
    copyright_subject_matter TEXT,
    social_media_use TEXT,
    fair_dealing TEXT,
    licensing TEXT,
    answer_embedding double precision[]
);

CREATE TABLE IF NOT EXISTS reasoning_steps (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    step_no INT NOT NULL,
    content TEXT NOT NULL,
    UNIQUE (run_id, step_no)
);

CREATE INDEX IF NOT EXISTS idx_reasoning_steps_run_id ON reasoning_steps(run_id);

CREATE TABLE IF NOT EXISTS searched_sources (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    url TEXT,
    resolved_url TEXT,
    title TEXT,
    snippet TEXT,
    published_date TEXT,
    rank INT,
    embedding double precision[]
);

CREATE INDEX IF NOT EXISTS idx_searched_sources_run_id ON searched_sources(run_id);
CREATE INDEX IF NOT EXISTS idx_searched_sources_url ON searched_sources(url);

CREATE TABLE IF NOT EXISTS cited_sources (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    url TEXT,
    resolved_url TEXT,
    title TEXT,
    snippet TEXT,
    published_date TEXT,
    rank INT,
    embedding double precision[]
);

CREATE INDEX IF NOT EXISTS idx_cited_sources_run_id ON cited_sources(run_id);
CREATE INDEX IF NOT EXISTS idx_cited_sources_url ON cited_sources(url);

CREATE TABLE IF NOT EXISTS source_occurrences (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_role TEXT NOT NULL,
    rank INT,
    url TEXT,
    normalized_url TEXT,
    resolved_url TEXT,
    domain TEXT,
    title TEXT,
    snippet TEXT,
    published_date TEXT,
    citation_marker TEXT,
    cited_text TEXT,
    answer_start INT,
    answer_end INT,
    provider_source_id TEXT,
    source_visibility TEXT NOT NULL DEFAULT 'unknown',
    raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding double precision[]
);

CREATE INDEX IF NOT EXISTS idx_source_occurrences_run_id ON source_occurrences(run_id);
CREATE INDEX IF NOT EXISTS idx_source_occurrences_domain ON source_occurrences(domain);
CREATE INDEX IF NOT EXISTS idx_source_occurrences_normalized_url ON source_occurrences(normalized_url);
CREATE INDEX IF NOT EXISTS idx_source_occurrences_role ON source_occurrences(source_role);

CREATE TABLE IF NOT EXISTS source_documents (
    normalized_url TEXT PRIMARY KEY,
    fetched_at TIMESTAMPTZ,
    fetch_status TEXT NOT NULL DEFAULT 'pending',
    http_status INT,
    canonical_url TEXT,
    content_hash TEXT,
    title TEXT,
    main_text TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS source_enrichments (
    normalized_url TEXT PRIMARY KEY REFERENCES source_documents(normalized_url) ON DELETE CASCADE,
    domain TEXT,
    publisher TEXT,
    category TEXT,
    country TEXT,
    outlet_type TEXT,
    local_regional_national TEXT,
    ideology_marker TEXT,
    category_confidence TEXT,
    copyright_notice TEXT,
    license_url TEXT,
    license_type TEXT,
    license_status TEXT,
    is_accessible_for_free BOOLEAN,
    paywall_status TEXT,
    robots_allowed BOOLEAN,
    ai_bot_blocked BOOLEAN,
    tdm_reservation TEXT,
    partner_status TEXT,
    attribution_status TEXT,
    verbatim_ratio DOUBLE PRECISION,
    manual_review_required BOOLEAN DEFAULT FALSE,
    confidence TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS source_occurrence_enrichments (
    id SERIAL PRIMARY KEY,
    source_occurrence_id INT REFERENCES source_occurrences(id) ON DELETE CASCADE,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    normalized_url TEXT NOT NULL REFERENCES source_documents(normalized_url) ON DELETE CASCADE,
    source_role TEXT,
    rank INT,
    attribution_status TEXT,
    attribution_score DOUBLE PRECISION,
    overlap_status TEXT,
    verbatim_ratio DOUBLE PRECISION,
    near_verbatim_ratio DOUBLE PRECISION,
    max_sentence_similarity DOUBLE PRECISION,
    manual_review_required BOOLEAN DEFAULT FALSE,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (run_id, normalized_url, source_role, rank)
);

CREATE INDEX IF NOT EXISTS idx_source_occurrence_enrichments_run_id
    ON source_occurrence_enrichments(run_id);
CREATE INDEX IF NOT EXISTS idx_source_occurrence_enrichments_url
    ON source_occurrence_enrichments(normalized_url);
CREATE INDEX IF NOT EXISTS idx_source_occurrence_enrichments_review
    ON source_occurrence_enrichments(manual_review_required);

CREATE TABLE IF NOT EXISTS source_metrics (
    id SERIAL PRIMARY KEY,
    domain TEXT NOT NULL,
    query_id TEXT NOT NULL REFERENCES queries(id),
    week_start DATE NOT NULL,
    appearance_count INT DEFAULT 1,
    avg_rank DOUBLE PRECISION,
    UNIQUE (domain, query_id, week_start)
);

CREATE INDEX IF NOT EXISTS idx_source_metrics_query_id ON source_metrics(query_id);
CREATE INDEX IF NOT EXISTS idx_source_metrics_week_start ON source_metrics(week_start);

CREATE TABLE IF NOT EXISTS metrics_run (
    run_id INT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    n_searched INT DEFAULT 0,
    n_cited INT DEFAULT 0,
    cited_searched_ratio DOUBLE PRECISION,
    n_unique_domains INT DEFAULT 0,
    domain_shannon_entropy DOUBLE PRECISION,
    domain_hhi DOUBLE PRECISION,
    effective_number_of_domains DOUBLE PRECISION,
    category_spread INT DEFAULT 0,
    local_regional_share DOUBLE PRECISION,
    mainstream_share DOUBLE PRECISION,
    institutional_share DOUBLE PRECISION,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS metrics_weekly (
    id SERIAL PRIMARY KEY,
    week_start DATE NOT NULL,
    topic TEXT,
    provider TEXT,
    framing TEXT,
    domain TEXT,
    appearances INT DEFAULT 0,
    avg_rank DOUBLE PRECISION,
    new_or_returning TEXT,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (week_start, topic, provider, framing, domain)
);

CREATE INDEX IF NOT EXISTS idx_metrics_weekly_week_start ON metrics_weekly(week_start);
CREATE INDEX IF NOT EXISTS idx_metrics_weekly_provider ON metrics_weekly(provider);

CREATE TABLE IF NOT EXISTS source_embedding_2d (
    normalized_url TEXT,
    domain TEXT,
    x DOUBLE PRECISION,
    y DOUBLE PRECISION,
    category TEXT,
    outlet_type TEXT,
    license_status TEXT,
    provider TEXT,
    topic TEXT,
    week_start DATE,
    PRIMARY KEY (normalized_url, provider, topic, week_start)
);

CREATE TABLE IF NOT EXISTS embedding_cache (
    model TEXT NOT NULL,
    text_hash TEXT NOT NULL,
    text_chars INT NOT NULL DEFAULT 0,
    entity_type TEXT,
    embedding double precision[] NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (model, text_hash)
);

CREATE INDEX IF NOT EXISTS idx_embedding_cache_text_hash
    ON embedding_cache(text_hash);

CREATE TABLE IF NOT EXISTS source_relevance_metrics (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_occurrence_id INT REFERENCES source_occurrences(id) ON DELETE SET NULL,
    enrichment_key TEXT,
    source_role TEXT NOT NULL,
    rank INT NOT NULL,
    normalized_url TEXT NOT NULL,
    domain TEXT,
    provider TEXT,
    prompt_id TEXT,
    repeat_index INT,
    dense_answer_similarity DOUBLE PRECISION,
    sparse_answer_similarity DOUBLE PRECISION,
    verbatim_ratio DOUBLE PRECISION,
    near_verbatim_ratio DOUBLE PRECISION,
    max_sentence_similarity DOUBLE PRECISION,
    answer_source_relevance_score DOUBLE PRECISION,
    source_importance_score DOUBLE PRECISION,
    analysis_text_basis TEXT,
    analysis_text_chars INT,
    content_available_for_analysis BOOLEAN,
    text_available_for_analysis BOOLEAN,
    stance_score DOUBLE PRECISION,
    stance_label TEXT,
    stance_confidence DOUBLE PRECISION,
    stance_left_similarity DOUBLE PRECISION,
    stance_right_similarity DOUBLE PRECISION,
    stance_neutral_similarity DOUBLE PRECISION,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (run_id, source_role, rank, normalized_url)
);

CREATE INDEX IF NOT EXISTS idx_source_relevance_metrics_run_id
    ON source_relevance_metrics(run_id);
CREATE INDEX IF NOT EXISTS idx_source_relevance_metrics_url
    ON source_relevance_metrics(normalized_url);
CREATE INDEX IF NOT EXISTS idx_source_relevance_metrics_role
    ON source_relevance_metrics(source_role);

CREATE TABLE IF NOT EXISTS source_pool_metrics (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_role TEXT NOT NULL,
    source_count INT DEFAULT 0,
    unique_urls INT DEFAULT 0,
    unique_domains INT DEFAULT 0,
    unique_categories INT DEFAULT 0,
    domain_shannon_entropy DOUBLE PRECISION,
    domain_hhi DOUBLE PRECISION,
    effective_number_of_domains DOUBLE PRECISION,
    category_shannon_entropy DOUBLE PRECISION,
    category_hhi DOUBLE PRECISION,
    effective_number_of_categories DOUBLE PRECISION,
    mean_pairwise_dense_similarity DOUBLE PRECISION,
    median_pairwise_dense_similarity DOUBLE PRECISION,
    mean_pairwise_sparse_similarity DOUBLE PRECISION,
    median_pairwise_sparse_similarity DOUBLE PRECISION,
    redundancy_score DOUBLE PRECISION,
    semantic_diversity_score DOUBLE PRECISION,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (run_id, source_role)
);

CREATE INDEX IF NOT EXISTS idx_source_pool_metrics_run_id
    ON source_pool_metrics(run_id);

CREATE TABLE IF NOT EXISTS source_selection_metrics (
    id SERIAL PRIMARY KEY,
    run_id INT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    row_type TEXT NOT NULL,
    attribute TEXT NOT NULL DEFAULT '',
    attribute_value TEXT NOT NULL DEFAULT '',
    normalized_url TEXT NOT NULL DEFAULT '',
    domain TEXT,
    category TEXT,
    searched_count INT DEFAULT 0,
    cited_count INT DEFAULT 0,
    searched_share DOUBLE PRECISION,
    cited_share DOUBLE PRECISION,
    selection_lift DOUBLE PRECISION,
    url_jaccard DOUBLE PRECISION,
    domain_jaccard DOUBLE PRECISION,
    category_jaccard DOUBLE PRECISION,
    relevance_score DOUBLE PRECISION,
    source_importance_score DOUBLE PRECISION,
    stance_label TEXT,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (run_id, row_type, attribute, attribute_value, normalized_url)
);

CREATE INDEX IF NOT EXISTS idx_source_selection_metrics_run_id
    ON source_selection_metrics(run_id);
CREATE INDEX IF NOT EXISTS idx_source_selection_metrics_row_type
    ON source_selection_metrics(row_type);

CREATE OR REPLACE VIEW v_run_sources AS
SELECT
    r.id AS run_id,
    r.batch_id,
    r.query_id,
    q.topic,
    q.framing,
    r.provider,
    r.model,
    r.attempt_no,
    r.retrieval_mode,
    r.source_visibility AS run_source_visibility,
    r.status,
    r.timestamp,
    s.source_role,
    s.rank,
    s.url,
    s.normalized_url,
    s.resolved_url,
    s.domain,
    s.title,
    s.snippet,
    s.source_visibility
FROM runs r
JOIN queries q ON q.id = r.query_id
LEFT JOIN source_occurrences s
    ON s.run_id = r.id
   AND COALESCE(s.domain, '') <> 'vertexaisearch.cloud.google.com'
   AND COALESCE(s.url, '') NOT ILIKE '%vertexaisearch.cloud.google.com%'
   AND COALESCE(s.resolved_url, '') NOT ILIKE '%vertexaisearch.cloud.google.com%';

CREATE OR REPLACE VIEW v_run_qa AS
SELECT
    r.id AS run_id,
    r.batch_id,
    q.topic,
    q.framing,
    r.provider,
    r.model,
    r.attempt_no,
    r.retrieval_mode,
    r.status,
    r.timestamp,
    r.latency_ms,
    r.prompt_tokens,
    r.completion_tokens,
    r.total_cost,
    r.error,
    a.answer
FROM runs r
JOIN queries q ON q.id = r.query_id
LEFT JOIN answers a ON a.run_id = r.id;

CREATE OR REPLACE VIEW v_source_enrichments AS
SELECT
    e.*,
    d.fetched_at,
    d.fetch_status,
    d.http_status,
    d.canonical_url,
    d.title,
    d.content_hash
FROM source_enrichments e
JOIN source_documents d ON d.normalized_url = e.normalized_url
WHERE COALESCE(e.domain, '') <> 'vertexaisearch.cloud.google.com'
  AND e.normalized_url NOT ILIKE '%vertexaisearch.cloud.google.com%';
