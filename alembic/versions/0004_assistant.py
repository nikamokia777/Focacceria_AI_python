"""The assistant's tables: texts with vectors, chats, saved answers, costs, approvals.

Needs an image with pgvector (docker-compose.yml: pgvector/pgvector on PostgreSQL 18).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE ai_threads (
    id VARCHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_ai_threads_updated_at ON ai_threads (updated_at);
CREATE INDEX ix_ai_threads_user_id ON ai_threads (user_id);

CREATE TABLE ai_messages (
    id VARCHAR(32) NOT NULL,
    thread_id VARCHAR(32) NOT NULL,
    role VARCHAR(10) NOT NULL,
    text TEXT NOT NULL,
    extra JSONB NOT NULL,
    rating INTEGER,
    comment VARCHAR(500) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(thread_id) REFERENCES ai_threads (id) ON DELETE CASCADE
);
CREATE INDEX ix_ai_messages_thread_id ON ai_messages (thread_id);

CREATE TABLE ai_answers (
    key VARCHAR(64) NOT NULL,
    answer JSONB NOT NULL,
    depends JSONB NOT NULL,
    stamp VARCHAR(32) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (key)
);
CREATE INDEX ix_ai_answers_expires_at ON ai_answers (expires_at);

CREATE TABLE ai_usage (
    id SERIAL NOT NULL,
    day VARCHAR(10) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    user_id INTEGER,
    agent VARCHAR(30) NOT NULL,
    model VARCHAR(80) NOT NULL,
    input_tokens INTEGER NOT NULL,
    cached_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    usd NUMERIC(12, 6) NOT NULL,
    ms INTEGER NOT NULL,
    cache_hit BOOLEAN NOT NULL,
    backup BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_ai_usage_day ON ai_usage (day, kind);

CREATE TABLE ai_actions (
    id VARCHAR(32) NOT NULL,
    type VARCHAR(30) NOT NULL,
    payload JSONB NOT NULL,
    summary_ka VARCHAR(300) NOT NULL,
    summary_en VARCHAR(300) NOT NULL,
    rows JSONB NOT NULL,
    before JSONB,
    required_role VARCHAR(20) NOT NULL,
    status VARCHAR(10) NOT NULL,
    created_by INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    decided_by INTEGER,
    decided_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    result JSONB,
    idempotency_key VARCHAR(64) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (idempotency_key)
);
CREATE INDEX ix_ai_actions_status ON ai_actions (status);

CREATE TABLE ai_audit (
    id SERIAL NOT NULL,
    action_id VARCHAR(32) NOT NULL,
    event VARCHAR(20) NOT NULL,
    user_id INTEGER,
    detail JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_ai_audit_action_id ON ai_audit (action_id);
"""

RAG = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE ai_documents (
    id            bigserial PRIMARY KEY,
    collection    text NOT NULL,
    key           text NOT NULL,          -- our name of the document inside the collection (a registry ID, a file name, a law's number)
    title         text NOT NULL,
    language      text NOT NULL DEFAULT 'ka',
    source_url    text,
    version_label text,
    valid_from    date,
    valid_to      date,
    content_hash  text NOT NULL,
    status        text NOT NULL DEFAULT 'active',
    roles         text[] NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (collection, key, version_label)
);

CREATE TABLE ai_chunks (
    id              bigserial PRIMARY KEY,
    document_id     bigint NOT NULL REFERENCES ai_documents(id) ON DELETE CASCADE,
    ordinal         int NOT NULL,
    heading_path    text NOT NULL DEFAULT '',
    article         text,
    content         text NOT NULL,
    token_count     int NOT NULL,
    content_hash    text NOT NULL,
    embedding       vector(1536),         -- empty until Google has answered; keyword search works without it
    embedding_model text,
    tsv             tsvector GENERATED ALWAYS AS (to_tsvector('simple', heading_path || ' ' || content)) STORED,
    metadata        jsonb NOT NULL DEFAULT '{}',
    UNIQUE (document_id, ordinal)
);
CREATE INDEX ix_ai_chunks_embedding ON ai_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX ix_ai_chunks_tsv ON ai_chunks USING gin (tsv);
CREATE INDEX ix_ai_chunks_trgm ON ai_chunks USING gin (content gin_trgm_ops);
CREATE INDEX ix_ai_chunks_article ON ai_chunks (article) WHERE article IS NOT NULL;

CREATE FUNCTION ai_audit_locked() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ai_audit rows cannot be changed or deleted';
END $$;
CREATE TRIGGER ai_audit_locked BEFORE UPDATE OR DELETE OR TRUNCATE ON ai_audit
    FOR EACH STATEMENT EXECUTE FUNCTION ai_audit_locked();
"""


def upgrade() -> None:
    for statement in _split(TABLES) + _split(RAG):
        op.execute(sa.text(statement))


def downgrade() -> None:
    op.execute("DROP TABLE ai_chunks, ai_documents, ai_audit, ai_actions, ai_usage, ai_answers, ai_messages, ai_threads")
    op.execute("DROP FUNCTION ai_audit_locked")
    op.execute("DROP TABLE IF EXISTS checkpoint_writes, checkpoint_blobs, checkpoints, checkpoint_migrations")  # LangGraph's own


def _split(sql: str) -> list[str]:
    """asyncpg takes one statement at a time. A function's body ($$ … $$) stays whole."""
    out, inside = [""], False
    for line in sql.splitlines():
        out[-1] += line + "\n"
        if line.count("$$") % 2:
            inside = not inside
        if not inside and line.split("--")[0].rstrip().endswith(";"):
            out.append("")
    return [s for s in out if s.strip()]
