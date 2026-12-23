
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.rag.repository_ingestor import RepositoryIngestor


@pytest.fixture
def dependencies():
    return {
        "repository_manager": MagicMock(),
        "parser": MagicMock(),
        "chunker": MagicMock(),
        "embedding_service": MagicMock(),
        "vector_store": MagicMock(),
    }


@pytest.fixture
def ingestor(dependencies):
    return RepositoryIngestor(**dependencies)


# ---------------------------------------------------------
# Constructor validation tests
# ---------------------------------------------------------

def test_rejects_invalid_max_file_size(dependencies):
    with pytest.raises(ValueError, match="max_file_size"):
        RepositoryIngestor(
            **dependencies,
            max_file_size=0,
        )


def test_rejects_invalid_embedding_batch_size(dependencies):
    with pytest.raises(ValueError, match="embedding_batch_size"):
        RepositoryIngestor(
            **dependencies,
            embedding_batch_size=0,
        )


# ---------------------------------------------------------
# File discovery and security tests
# ---------------------------------------------------------

def test_discovers_python_files(tmp_path, ingestor):
    (tmp_path / "main.py").write_text(
        "def main(): pass",
        encoding="utf-8",
    )

    (tmp_path / "utils.py").write_text(
        "def helper(): pass",
        encoding="utf-8",
    )

    (tmp_path / "notes.txt").write_text(
        "Not Python",
        encoding="utf-8",
    )

    discovered = ingestor._discover_python_files(tmp_path)

    assert len(discovered) == 2
    assert [path.name for path in discovered] == [
        "main.py",
        "utils.py",
    ]


def test_excludes_generated_directories(tmp_path, ingestor):
    (tmp_path / "main.py").write_text(
        "def main(): pass",
        encoding="utf-8",
    )

    excluded = tmp_path / "__pycache__"
    excluded.mkdir()

    (excluded / "generated.py").write_text(
        "def generated(): pass",
        encoding="utf-8",
    )

    discovered = ingestor._discover_python_files(tmp_path)

    assert len(discovered) == 1
    assert discovered[0].name == "main.py"


def test_skips_oversized_files(tmp_path, dependencies):
    ingestor = RepositoryIngestor(
        **dependencies,
        max_file_size=10,
    )

    file_path = tmp_path / "large.py"

    file_path.write_text(
        "def very_large_function(): pass",
        encoding="utf-8",
    )

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        file_path,
    )


def test_rejects_files_outside_repository(tmp_path, ingestor):
    outside = tmp_path.parent / "outside.py"

    outside.write_text(
        "def outside(): pass",
        encoding="utf-8",
    )

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        outside,
    )


def test_accepts_safe_python_file(tmp_path, ingestor):
    file_path = tmp_path / "main.py"

    file_path.write_text(
        "def main(): return True",
        encoding="utf-8",
    )

    assert ingestor._is_safe_file(
        tmp_path.resolve(),
        file_path,
    )


def test_rejects_missing_file(tmp_path, ingestor):
    missing_file = tmp_path / "missing.py"

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        missing_file,
    )


def test_rejects_sensitive_filename(tmp_path, ingestor):
    sensitive_file = tmp_path / "credentials"

    sensitive_file.write_text(
        "sensitive content",
        encoding="utf-8",
    )

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        sensitive_file,
    )


def test_rejects_env_filename(tmp_path, ingestor):
    env_file = tmp_path / ".env.py"

    env_file.write_text(
        "SECRET_KEY = 'example'",
        encoding="utf-8",
    )

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        env_file,
    )


def test_rejects_private_key_extension(tmp_path, ingestor):
    key_file = tmp_path / "private.pem"

    key_file.write_text(
        "example key content",
        encoding="utf-8",
    )

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        key_file,
    )


# ---------------------------------------------------------
# Successful repository ingestion tests
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_successful_repository_ingestion(
    tmp_path,
    dependencies,
):
    repository_manager = dependencies["repository_manager"]
    parser = dependencies["parser"]
    chunker = dependencies["chunker"]
    embedding_service = dependencies["embedding_service"]
    vector_store = dependencies["vector_store"]

    source_file = tmp_path / "main.py"

    source_file.write_text(
        "def authenticate():\n"
        "    return True\n",
        encoding="utf-8",
    )

    symbol = MagicMock()
    chunk = MagicMock()
    chunk.content = "def authenticate(): return True"

    parser.parse.return_value = [symbol]
    chunker.chunk.return_value = [chunk]

    embedding_service.embed_documents = AsyncMock(
        return_value=[[0.1] * 768]
    )

    vector_store.add_chunks.return_value = 1

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    repository_manager.checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.repository == "test-owner/test-repo"
    assert result.commit_sha == "a" * 40
    assert result.files_scanned == 1
    assert result.python_files_found == 1
    assert result.files_processed == 1
    assert result.chunks_generated == 1
    assert result.chunks_stored == 1

    parser.parse.assert_called_once()
    chunker.chunk.assert_called_once_with([symbol])

    embedding_service.embed_documents.assert_awaited_once_with(
        ["def authenticate(): return True"]
    )

    vector_store.add_chunks.assert_called_once()


# ---------------------------------------------------------
# Input validation tests
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_ingestion_rejects_empty_owner(ingestor):
    with pytest.raises(
        ValueError,
        match="Repository owner cannot be empty",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner=" ",
            repo="test-repo",
            commit_sha="a" * 40,
        )


@pytest.mark.asyncio
async def test_ingestion_rejects_empty_repo_name(ingestor):
    with pytest.raises(
        ValueError,
        match="Repository name cannot be empty",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo=" ",
            commit_sha="a" * 40,
        )


@pytest.mark.asyncio
async def test_ingestion_rejects_empty_commit_sha(ingestor):
    with pytest.raises(
        ValueError,
        match="Commit SHA cannot be empty",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo="test-repo",
            commit_sha=" ",
        )


@pytest.mark.asyncio
async def test_ingestion_rejects_invalid_checkout_directory(
    dependencies,
    tmp_path,
):
    repository_manager = dependencies["repository_manager"]

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path / "missing-directory"

    repository_manager.checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    with pytest.raises(
        ValueError,
        match="did not produce a directory",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo="test-repo",
            commit_sha="a" * 40,
        )


# ---------------------------------------------------------
# Empty file and parsing tests
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_empty_python_file_is_skipped(
    tmp_path,
    dependencies,
):
    (tmp_path / "empty.py").write_text(
        "   \n  ",
        encoding="utf-8",
    )

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.files_scanned == 1
    assert result.python_files_found == 0
    assert result.files_skipped == 1

    dependencies["parser"].parse.assert_not_called()


@pytest.mark.asyncio
async def test_file_with_no_symbols_is_processed(
    tmp_path,
    dependencies,
):
    (tmp_path / "main.py").write_text(
        "# Only a comment",
        encoding="utf-8",
    )

    dependencies["parser"].parse.return_value = []

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.python_files_found == 1
    assert result.files_processed == 1
    assert result.chunks_generated == 0
    assert result.chunks_stored == 0

    dependencies["chunker"].chunk.assert_not_called()


@pytest.mark.asyncio
async def test_file_with_no_chunks_is_processed(
    tmp_path,
    dependencies,
):
    (tmp_path / "main.py").write_text(
        "def main(): pass",
        encoding="utf-8",
    )

    dependencies["parser"].parse.return_value = [MagicMock()]
    dependencies["chunker"].chunk.return_value = []

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.files_processed == 1
    assert result.chunks_generated == 0
    assert result.chunks_stored == 0

    dependencies["embedding_service"].embed_documents.assert_not_called()


# ---------------------------------------------------------
# Embedding failure test
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_ingestion_propagates_embedding_failure(
    tmp_path,
    dependencies,
):
    repository_manager = dependencies["repository_manager"]
    parser = dependencies["parser"]
    chunker = dependencies["chunker"]
    embedding_service = dependencies["embedding_service"]
    vector_store = dependencies["vector_store"]

    (tmp_path / "main.py").write_text(
        "def main(): return True",
        encoding="utf-8",
    )

    parser.parse.return_value = [MagicMock()]

    chunker.chunk.return_value = [
        MagicMock(content="def main(): return True")
    ]

    embedding_service.embed_documents = AsyncMock(
        side_effect=RuntimeError("Gemini unavailable")
    )

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    repository_manager.checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    with pytest.raises(
        RuntimeError,
        match="Gemini unavailable",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo="test-repo",
            commit_sha="a" * 40,
        )

    vector_store.add_chunks.assert_not_called()


# ---------------------------------------------------------
# Multiple embedding batch test
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_ingestion_processes_chunks_in_multiple_batches(
    tmp_path,
    dependencies,
):
    (tmp_path / "main.py").write_text(
        "def first(): pass\n"
        "def second(): pass\n"
        "def third(): pass\n",
        encoding="utf-8",
    )

    chunks = [
        MagicMock(content="def first(): pass"),
        MagicMock(content="def second(): pass"),
        MagicMock(content="def third(): pass"),
    ]

    dependencies["parser"].parse.return_value = [MagicMock()]
    dependencies["chunker"].chunk.return_value = chunks

    dependencies["embedding_service"].embed_documents = AsyncMock(
        side_effect=[
            [[0.1] * 768, [0.2] * 768],
            [[0.3] * 768],
        ]
    )

    dependencies["vector_store"].add_chunks.side_effect = [2, 1]

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(
        **dependencies,
        embedding_batch_size=2,
    )

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.chunks_generated == 3
    assert result.chunks_stored == 3

    embedding_service = dependencies["embedding_service"]

    assert embedding_service.embed_documents.await_count == 2

    embedding_service.embed_documents.assert_any_await(
        [
            "def first(): pass",
            "def second(): pass",
        ]
    )

    embedding_service.embed_documents.assert_any_await(
        ["def third(): pass"]
    )

    vector_store = dependencies["vector_store"]

    assert vector_store.add_chunks.call_count == 2


# ---------------------------------------------------------
# Checkout failure test
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_ingestion_propagates_checkout_failure(
    dependencies,
    tmp_path,
):
    @asynccontextmanager
    async def fake_checkout(**kwargs):
        raise RuntimeError("GitHub checkout failed")
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    with pytest.raises(
        RuntimeError,
        match="GitHub checkout failed",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo="test-repo",
            commit_sha="a" * 40,
        )


# ---------------------------------------------------------
# Vector store failure test
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_ingestion_propagates_vector_store_failure(
    tmp_path,
    dependencies,
):
    (tmp_path / "main.py").write_text(
        "def main(): return True",
        encoding="utf-8",
    )

    dependencies["parser"].parse.return_value = [MagicMock()]

    dependencies["chunker"].chunk.return_value = [
        MagicMock(content="def main(): return True")
    ]

    dependencies["embedding_service"].embed_documents = AsyncMock(
        return_value=[[0.1] * 768]
    )

    dependencies["vector_store"].add_chunks.side_effect = (
        RuntimeError("Vector database unavailable")
    )

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    with pytest.raises(
        RuntimeError,
        match="Vector database unavailable",
    ):
        await ingestor.ingest(
            db=MagicMock(),
            owner="test-owner",
            repo="test-repo",
            commit_sha="a" * 40,
        )

    dependencies["embedding_service"].embed_documents.assert_awaited_once()
    dependencies["vector_store"].add_chunks.assert_called_once()

@pytest.mark.asyncio
async def test_ingestion_skips_unsafe_file(
    tmp_path,
    dependencies,
):
    (tmp_path / "large.py").write_text(
        "def very_large_function(): return True",
        encoding="utf-8",
    )

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(
        **dependencies,
        max_file_size=10,
    )

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.files_scanned == 1
    assert result.files_skipped == 1
    assert result.python_files_found == 0
    dependencies["parser"].parse.assert_not_called()
    
@pytest.mark.asyncio
async def test_ingestion_skips_file_when_reading_fails(
    tmp_path,
    dependencies,
    monkeypatch,
):
    from pathlib import Path

    (tmp_path / "main.py").write_text(
        "def main(): pass",
        encoding="utf-8",
    )

    def fail_read(*args, **kwargs):
        raise OSError("Permission denied")

    monkeypatch.setattr(Path, "read_text", fail_read)

    @asynccontextmanager
    async def fake_checkout(**kwargs):
        yield tmp_path

    dependencies["repository_manager"].checkout = fake_checkout

    ingestor = RepositoryIngestor(**dependencies)

    result = await ingestor.ingest(
        db=MagicMock(),
        owner="test-owner",
        repo="test-repo",
        commit_sha="a" * 40,
    )

    assert result.files_scanned == 1
    assert result.files_skipped == 1
    assert result.python_files_found == 0

    dependencies["parser"].parse.assert_not_called()


def test_rejects_symlink_file(tmp_path, ingestor):
    target = tmp_path / "target.py"

    target.write_text(
        "def main(): pass",
        encoding="utf-8",
    )

    symlink = tmp_path / "linked.py"

    try:
        symlink.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation unavailable on this system.")

    assert not ingestor._is_safe_file(
        tmp_path.resolve(),
        symlink,
    )
