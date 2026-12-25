"""The vector index is built more carefully (ef_construction 64 -> 200).

Measured on 50,000 pieces with 100 questions, ef_search 200: 64 finds 89-90% of the ten nearest, 200 finds 98%.
Building takes about three times longer, which matters only with tens of thousands of pieces.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _build(ef_construction: int) -> None:
    op.execute("DROP INDEX ix_ai_chunks_embedding")
    op.execute("CREATE INDEX ix_ai_chunks_embedding ON ai_chunks USING hnsw (embedding vector_cosine_ops) "
               f"WITH (m = 16, ef_construction = {ef_construction})")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _build(200)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _build(64)
