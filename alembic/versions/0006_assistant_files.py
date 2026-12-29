"""Files the assistant makes for download: their content, each for one person and one chat.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-29
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE ai_files (
        id VARCHAR(32) NOT NULL,
        user_id INTEGER NOT NULL,
        thread_id VARCHAR(32),
        content JSONB NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(thread_id) REFERENCES ai_threads (id) ON DELETE CASCADE
    )""")
    op.execute("CREATE INDEX ix_ai_files_thread_id ON ai_files (thread_id)")


def downgrade() -> None:
    op.execute("DROP TABLE ai_files")
