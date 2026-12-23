import math
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.database.models import CodeChunk as CodeChunkModel
from app.rag.code_chunker import CodeChunk as ParsedCodeChunk

VECTOR_DIMENSIONS = 768
IDENTITY_CONSTRAINT = "uq_code_chunks_identity"


@dataclass(frozen=True)
class RetrievedChunk:
    """A stored code chunk with its cosine similarity score."""

    code_chunk: CodeChunkModel
    similarity_score: float


class VectorStore:
    """Store and retrieve code chunks using PostgreSQL pgvector."""

    @staticmethod
    def _validate_embedding(
        embedding: Sequence[float],
        position: int | None = None,
    ) -> list[float]:
        """Validate and normalize an embedding vector."""

        if len(embedding) != VECTOR_DIMENSIONS:
            location = (
                f" at position {position}" if position is not None else ""
            )
            raise ValueError(
                f"Expected {VECTOR_DIMENSIONS} embedding dimensions"
                f"{location}, received {len(embedding)}."
            )

        try:
            vector = [float(value) for value in embedding]
        except (TypeError, ValueError) as exc:
            raise ValueError("Embedding values must be numeric.") from exc

        if not all(math.isfinite(value) for value in vector):
            raise ValueError("Embedding values must be finite numbers.")

        return vector

    @staticmethod
    def _validate_scope(
        repository: str,
        commit_sha: str,
    ) -> None:
        """Validate repository and commit identifiers."""

        if not repository or not repository.strip():
            raise ValueError("Repository cannot be empty.")

        if len(repository) > 255:
            raise ValueError("Repository cannot exceed 255 characters.")

        if not commit_sha or not commit_sha.strip():
            raise ValueError("Commit SHA cannot be empty.")

        if len(commit_sha) > 40:
            raise ValueError("Commit SHA cannot exceed 40 characters.")

    def add_chunks(
        self,
        db: Session,
        repository: str,
        commit_sha: str,
        file_path: str,
        chunks: Sequence[ParsedCodeChunk],
        embeddings: Sequence[Sequence[float]],
    ) -> int:
        """Insert code chunks and embeddings in one transaction.

        Existing chunks with the same identity are skipped.
        Returns the number of newly inserted chunks.
        """

        self._validate_scope(repository, commit_sha)

        if not file_path or not file_path.strip():
            raise ValueError("File path cannot be empty.")

        if len(chunks) != len(embeddings):
            raise ValueError(
                "The number of chunks must match the number of embeddings."
            )

        if not chunks:
            return 0

        records = []

        for position, (chunk, embedding) in enumerate(
            zip(chunks, embeddings, strict=True)
        ):
            if not chunk.content.strip():
                raise ValueError(
                    f"Chunk at position {position} cannot be empty."
                )

            vector = self._validate_embedding(
                embedding,
                position=position,
            )

            records.append(
                {
                    "repository": repository,
                    "commit_sha": commit_sha,
                    "file_path": file_path,
                    "symbol_name": chunk.symbol_name,
                    "qualified_name": chunk.qualified_name,
                    "symbol_type": chunk.symbol_type,
                    "chunk_index": chunk.chunk_index,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "content": chunk.content,
                    "embedding": vector,
                }
            )

        statement = (
            pg_insert(CodeChunkModel)
            .values(records)
            .on_conflict_do_nothing(
                constraint=IDENTITY_CONSTRAINT,
            )
        )

        try:
            result = db.execute(statement)
            inserted_count = result.rowcount or 0
            db.commit()
            return inserted_count

        except Exception:
            db.rollback()
            raise

    def search(
        self,
        db: Session,
        repository: str,
        commit_sha: str,
        query_embedding: Sequence[float],
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Find relevant code chunks using cosine similarity."""

        self._validate_scope(repository, commit_sha)

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        vector = self._validate_embedding(query_embedding)

        distance = CodeChunkModel.embedding.cosine_distance(
            vector
        ).label("distance")

        statement = (
            select(CodeChunkModel, distance)
            .where(
                CodeChunkModel.repository == repository,
                CodeChunkModel.commit_sha == commit_sha,
            )
            .order_by(distance.asc())
            .limit(top_k)
        )

        results = db.execute(statement).all()

        return [
            RetrievedChunk(
                code_chunk=code_chunk,
                similarity_score=1.0 - float(distance_value),
            )
            for code_chunk, distance_value in results
        ]
