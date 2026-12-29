"""What was read from the photos, PDFs and Excel files a person attached in the assistant's chat. Never the file itself.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-29
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE ai_uploads (
        id VARCHAR(32) NOT NULL,
        user_id INTEGER NOT NULL,
        thread_id VARCHAR(32),
        name VARCHAR(120) NOT NULL,
        kind VARCHAR(10) NOT NULL,
        reading JSONB NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(thread_id) REFERENCES ai_threads (id) ON DELETE CASCADE
    )""")
    op.execute("CREATE INDEX ix_ai_uploads_thread_id ON ai_uploads (thread_id)")


def downgrade() -> None:
    op.execute("DROP TABLE ai_uploads")
