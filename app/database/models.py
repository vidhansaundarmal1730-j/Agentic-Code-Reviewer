
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class Review(Base):
    """Store GitHub pull request review information."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    repository: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    pull_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    pull_request_title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    base_branch: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    head_branch: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    head_sha: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    findings_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    review_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    findings: Mapped[list["Finding"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
    )


class Finding(Base):
    """Store individual code review findings and approval status."""

    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    review_id: Mapped[int] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    sources: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    confidence: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    line_start: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    line_end: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    evidence: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    recommendation: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    is_actionable: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    approval_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default=text("'pending'"),
        nullable=False,
    )

    published: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    github_review_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    review: Mapped["Review"] = relationship(
        back_populates="findings",
    )


class CodeChunk(Base):
    """Store source code chunks and their vector embeddings."""

    __tablename__ = "code_chunks"

    __table_args__ = (
        UniqueConstraint(
            "repository",
            "commit_sha",
            "file_path",
            "qualified_name",
            "chunk_index",
            name="uq_code_chunks_identity",
        ),
        Index(
            "ix_code_chunks_repository_commit",
            "repository",
            "commit_sha",
        ),
        Index(
            "ix_code_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={
                "embedding": "vector_cosine_ops",
            },
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    repository: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    commit_sha: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    symbol_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    qualified_name: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    symbol_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    start_line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    end_line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    embedding: Mapped[list[float]] = mapped_column(
        Vector(768),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
