
import logging
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.github.repository_manager import RepositoryManager
from app.rag.code_parser import PythonCodeParser
from app.rag.code_chunker import CodeChunker
from app.rag.embedding_service import EmbeddingService
from app.rag.vector_store import VectorStore


logger = logging.getLogger(__name__)


# Directories that should never be indexed.
EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "site-packages",
    ".idea",
    ".vscode",
}

# Files that may contain credentials or sensitive information.
SENSITIVE_FILENAMES = {
    ".env",
    "credentials",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
    "private_key",
}

DEFAULT_MAX_FILE_SIZE = 1_000_000
DEFAULT_EMBEDDING_BATCH_SIZE = 32


@dataclass(frozen=True)
class IngestionResult:
    """Summary of a repository ingestion operation."""

    repository: str
    commit_sha: str
    files_scanned: int
    python_files_found: int
    files_processed: int
    files_skipped: int
    chunks_generated: int
    chunks_stored: int


class RepositoryIngestor:
    """
    Download, parse, chunk, embed and store a GitHub repository.

    Dependencies are injectable to support isolated unit testing.
    """

    def __init__(
        self,
        repository_manager: RepositoryManager | None = None,
        parser: PythonCodeParser | None = None,
        chunker: CodeChunker | None = None,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStore | None = None,
        max_file_size: int = DEFAULT_MAX_FILE_SIZE,
        embedding_batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
    ) -> None:

        if max_file_size <= 0:
            raise ValueError("max_file_size must be greater than zero.")

        if embedding_batch_size <= 0:
            raise ValueError(
                "embedding_batch_size must be greater than zero."
            )

        self.repository_manager = (
            repository_manager or RepositoryManager()
        )
        self.parser = parser or PythonCodeParser()
        self.chunker = chunker or CodeChunker()
        self.embedding_service = (
            embedding_service or EmbeddingService()
        )
        self.vector_store = vector_store or VectorStore()

        self.max_file_size = max_file_size
        self.embedding_batch_size = embedding_batch_size

    async def ingest(
        self,
        db: Session,
        owner: str,
        repo: str,
        commit_sha: str,
    ) -> IngestionResult:
        """
        Ingest a specific GitHub repository commit.

        Returns metadata describing the completed ingestion.
        """

        if not owner or not owner.strip():
            raise ValueError("Repository owner cannot be empty.")

        if not repo or not repo.strip():
            raise ValueError("Repository name cannot be empty.")

        if not commit_sha or not commit_sha.strip():
            raise ValueError("Commit SHA cannot be empty.")

        repository = f"{owner}/{repo}"

        files_scanned = 0
        python_files_found = 0
        files_processed = 0
        files_skipped = 0
        chunks_generated = 0
        chunks_stored = 0

        logger.info(
            "Starting repository ingestion: %s at commit %s",
            repository,
            commit_sha,
        )

        async with self.repository_manager.checkout(
            owner=owner,
            repo=repo,
            commit_sha=commit_sha,
        ) as repository_path:

            root = Path(repository_path).resolve()

            if not root.is_dir():
                raise ValueError(
                    "Repository checkout did not produce a directory."
                )

            python_files = self._discover_python_files(root)

            for file_path in python_files:
                files_scanned += 1

                if not self._is_safe_file(root, file_path):
                    files_skipped += 1
                    continue

                try:
                    source_code = file_path.read_text(
                        encoding="utf-8"
                    )

                    if not source_code.strip():
                        files_skipped += 1
                        continue

                except (OSError, UnicodeError):
                    logger.warning(
                        "Could not read source file: %s",
                        file_path,
                        exc_info=True,
                    )
                    files_skipped += 1
                    continue

                python_files_found += 1

                symbols = self.parser.parse(source_code)

                if not symbols:
                    files_processed += 1
                    continue

                chunks = self.chunker.chunk(symbols)

                if not chunks:
                    files_processed += 1
                    continue

                relative_path = file_path.relative_to(
                    root
                ).as_posix()

                chunks_generated += len(chunks)

                # Generate and store embeddings in bounded batches.
                for start in range(
                    0,
                    len(chunks),
                    self.embedding_batch_size,
                ):
                    batch = chunks[
                        start : start + self.embedding_batch_size
                    ]

                    documents = [
                        chunk.content for chunk in batch
                    ]

                    embeddings = (
                        await self.embedding_service.embed_documents(
                            documents
                        )
                    )

                    stored = self.vector_store.add_chunks(
                        db=db,
                        repository=repository,
                        commit_sha=commit_sha,
                        file_path=relative_path,
                        chunks=batch,
                        embeddings=embeddings,
                    )

                    chunks_stored += stored

                files_processed += 1

                logger.info(
                    "Processed %s: %d chunks",
                    relative_path,
                    len(chunks),
                )

        result = IngestionResult(
            repository=repository,
            commit_sha=commit_sha,
            files_scanned=files_scanned,
            python_files_found=python_files_found,
            files_processed=files_processed,
            files_skipped=files_skipped,
            chunks_generated=chunks_generated,
            chunks_stored=chunks_stored,
        )

        logger.info(
            "Repository ingestion completed: %s | "
            "Files processed: %d | Chunks stored: %d",
            repository,
            files_processed,
            chunks_stored,
        )

        return result

    @staticmethod
    def _discover_python_files(root: Path) -> list[Path]:
        """Discover Python files while pruning excluded directories."""

        python_files: list[Path] = []

        import os

        for current_directory, directories, filenames in os.walk(
            root,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current_directory)

            directories[:] = [
                directory
                for directory in directories
                if directory.lower() not in EXCLUDED_DIRECTORIES
                and not (current_path / directory).is_symlink()
            ]

            for filename in filenames:
                file_path = current_path / filename

                if file_path.suffix.lower() == ".py":
                    python_files.append(file_path)

        return sorted(python_files)

    def _is_safe_file(
        self,
        root: Path,
        file_path: Path,
    ) -> bool:
        """Check whether a Python source file is safe to process."""

        if file_path.is_symlink():
            return False

        try:
            resolved_path = file_path.resolve(strict=True)

            if not resolved_path.is_relative_to(root):
                return False

            if resolved_path.stat().st_size > self.max_file_size:
                logger.warning(
                    "Skipping oversized file: %s",
                    file_path,
                )
                return False

        except OSError:
            return False

        filename = file_path.name.lower()

        if filename in SENSITIVE_FILENAMES:
            return False

        if filename.startswith(".env"):
            return False

        if any(
            filename.endswith(extension)
            for extension in (".pem", ".key", ".p12", ".pfx")
        ):
            return False

        return True
