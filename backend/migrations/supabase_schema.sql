-- =============================================================================
-- ALUMNX AI - Supabase PostgreSQL Schema
-- Run this in your Supabase SQL Editor if you prefer SQL migrations over
-- automatic SQLAlchemy table creation.
-- =============================================================================

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_role ON users (role);

CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL DEFAULT 'New Conversation',
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations (user_id);
CREATE INDEX IF NOT EXISTS ix_conversations_created_at ON conversations (created_at);

CREATE TABLE IF NOT EXISTS messages (
    id VARCHAR(36) PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    sources_json JSONB,
    latency_ms INTEGER,
    model_name VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages (conversation_id);
CREATE INDEX IF NOT EXISTS ix_messages_created_at ON messages (created_at);

CREATE TABLE IF NOT EXISTS resume_uploads (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    original_filename VARCHAR(255) NOT NULL,
    file_type VARCHAR(20) NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256_hash VARCHAR(64) NOT NULL,
    raw_text TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'parsed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_resume_uploads_user_id ON resume_uploads (user_id);

CREATE TABLE IF NOT EXISTS resume_profiles (
    id VARCHAR(36) PRIMARY KEY,
    resume_id VARCHAR(36) NOT NULL UNIQUE REFERENCES resume_uploads(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    skills_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    technical_skills_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    programming_languages_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    frameworks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    education_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    qualifications_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    work_experience_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    internships_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    projects_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    certifications_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    experience_level VARCHAR(50) NOT NULL DEFAULT 'entry',
    years_experience_est DOUBLE PRECISION,
    ai_analysis_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_resume_profiles_user_id ON resume_profiles (user_id);

CREATE TABLE IF NOT EXISTS job_recommendations (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    resume_id VARCHAR(36) REFERENCES resume_uploads(id) ON DELETE SET NULL,
    search_mode VARCHAR(20) NOT NULL DEFAULT 'keyword',
    query VARCHAR(500),
    job_title VARCHAR(300) NOT NULL,
    company VARCHAR(255),
    location VARCHAR(255),
    employment_type VARCHAR(100),
    description_summary TEXT,
    job_url VARCHAR(1000),
    match_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    score_breakdown_json JSONB,
    matching_skills_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_skills_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    match_explanation TEXT,
    recommended_preparation JSONB NOT NULL DEFAULT '[]'::jsonb,
    raw_payload_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_job_recommendations_user_id ON job_recommendations (user_id);
CREATE INDEX IF NOT EXISTS ix_job_recommendations_match_score ON job_recommendations (match_score);

CREATE TABLE IF NOT EXISTS token_usage (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    conversation_id VARCHAR(36) REFERENCES conversations(id) ON DELETE CASCADE,
    message_id VARCHAR(36) REFERENCES messages(id) ON DELETE SET NULL,
    stage VARCHAR(50) NOT NULL,
    model_name VARCHAR(120) NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd DOUBLE PRECISION,
    cost_configured BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_token_usage_conv_created ON token_usage (conversation_id, created_at);
CREATE INDEX IF NOT EXISTS ix_token_usage_stage ON token_usage (stage);

CREATE TABLE IF NOT EXISTS user_feedback (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conversation_id VARCHAR(36) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id VARCHAR(36) NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    feedback_category VARCHAR(20) NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_user_feedback_category ON user_feedback (feedback_category);

CREATE TABLE IF NOT EXISTS sentiment_analysis (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    conversation_id VARCHAR(36) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id VARCHAR(36) REFERENCES messages(id) ON DELETE CASCADE,
    sentiment VARCHAR(20) NOT NULL,
    confidence DOUBLE PRECISION,
    source VARCHAR(30) NOT NULL DEFAULT 'ai_evaluated',
    rationale TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_sentiment_analysis_sentiment ON sentiment_analysis (sentiment);

CREATE TABLE IF NOT EXISTS query_categories (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    conversation_id VARCHAR(36) NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id VARCHAR(36) NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    category VARCHAR(80) NOT NULL,
    confidence DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_query_categories_category ON query_categories (category);
