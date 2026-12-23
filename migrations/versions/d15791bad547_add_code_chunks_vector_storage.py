
"""add code chunks vector storage

Revision ID: d15791bad547
Revises: 3186ff5c95d4
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = "d15791bad547"
down_revision: str | Sequence[str] | None = "3186ff5c95d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create code chunk storage with vector embeddings."""

    # Ensure the PostgreSQL vector extension is available.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "code_chunks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("repository", sa.String(length=255), nullable=False),
        sa.Column("commit_sha", sa.String(length=40), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("symbol_name", sa.String(length=255), nullable=False),
        sa.Column("qualified_name", sa.String(length=500), nullable=False),
        sa.Column("symbol_type", sa.String(length=50), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "repository",
            "commit_sha",
            "file_path",
            "qualified_name",
            "chunk_index",
            name="uq_code_chunks_identity",
        ),
    )

    # Index for primary-key lookup, matching the SQLAlchemy model.
    op.create_index(
        "ix_code_chunks_id",
        "code_chunks",
        ["id"],
        unique=False,
    )

    # Efficient repository and commit filtering.
    op.create_index(
        "ix_code_chunks_repository_commit",
        "code_chunks",
        ["repository", "commit_sha"],
        unique=False,
    )

    # Approximate nearest-neighbor search using cosine distance.
    op.create_index(
        "ix_code_chunks_embedding_hnsw",
        "code_chunks",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    """Remove code chunk storage."""

    # Keep the vector extension because other tables may use it.
    op.drop_table("code_chunks")
