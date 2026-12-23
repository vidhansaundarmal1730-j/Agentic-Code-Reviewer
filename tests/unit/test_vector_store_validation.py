
from unittest.mock import MagicMock

import pytest

from app.rag.code_chunker import CodeChunk
from app.rag.vector_store import VectorStore


@pytest.fixture
def vector_store():
    return VectorStore()


@pytest.fixture
def sample_chunk():
    return CodeChunk(
        symbol_name="login",
        symbol_type="function",
        qualified_name="AuthService.login",
        chunk_index=0,
        start_line=10,
        end_line=15,
        content="def login():\n    return True",
    )


@pytest.mark.parametrize(
    ("repository", "commit_sha", "expected_message"),
    [
        ("", "a" * 40, "Repository cannot be empty"),
        ("   ", "a" * 40, "Repository cannot be empty"),
        ("r" * 256, "a" * 40, "Repository cannot exceed 255"),
        ("owner/project", "", "Commit SHA cannot be empty"),
        ("owner/project", "   ", "Commit SHA cannot be empty"),
        ("owner/project", "a" * 41, "Commit SHA cannot exceed 40"),
    ],
)
def test_add_chunks_rejects_invalid_scope(
    vector_store,
    sample_chunk,
    repository,
    commit_sha,
    expected_message,
):
    db = MagicMock()

    with pytest.raises(ValueError, match=expected_message):
        vector_store.add_chunks(
            db=db,
            repository=repository,
            commit_sha=commit_sha,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[[0.1] * 768],
        )

    db.execute.assert_not_called()


@pytest.mark.parametrize(
    "file_path",
    ["", "   "],
)
def test_add_chunks_rejects_empty_file_path(
    vector_store,
    sample_chunk,
    file_path,
):
    db = MagicMock()

    with pytest.raises(ValueError, match="File path cannot be empty"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path=file_path,
            chunks=[sample_chunk],
            embeddings=[[0.1] * 768],
        )

    db.execute.assert_not_called()


def test_add_chunks_returns_zero_for_empty_chunks(vector_store):
    db = MagicMock()

    inserted = vector_store.add_chunks(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        file_path="auth.py",
        chunks=[],
        embeddings=[],
    )

    assert inserted == 0
    db.execute.assert_not_called()
    db.commit.assert_not_called()


def test_add_chunks_rejects_empty_chunk_content(
    vector_store,
    sample_chunk,
):
    db = MagicMock()

    empty_chunk = CodeChunk(
        symbol_name=sample_chunk.symbol_name,
        symbol_type=sample_chunk.symbol_type,
        qualified_name=sample_chunk.qualified_name,
        chunk_index=sample_chunk.chunk_index,
        start_line=sample_chunk.start_line,
        end_line=sample_chunk.end_line,
        content="   ",
    )

    with pytest.raises(ValueError, match="Chunk at position 0 cannot be empty"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[empty_chunk],
            embeddings=[[0.1] * 768],
        )

    db.execute.assert_not_called()


@pytest.mark.parametrize(
    "invalid_value",
    ["not-a-number", None, object()],
)
def test_add_chunks_rejects_non_numeric_embedding(
    vector_store,
    sample_chunk,
    invalid_value,
):
    db = MagicMock()
    embedding = [0.1] * 768
    embedding[0] = invalid_value

    with pytest.raises(ValueError, match="Embedding values must be numeric"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[embedding],
        )

    db.execute.assert_not_called()


def test_search_rejects_invalid_repository(vector_store):
    db = MagicMock()

    with pytest.raises(ValueError, match="Repository cannot be empty"):
        vector_store.search(
            db=db,
            repository=" ",
            commit_sha="a" * 40,
            query_embedding=[0.1] * 768,
        )

    db.execute.assert_not_called()


def test_search_rejects_invalid_commit_sha(vector_store):
    db = MagicMock()

    with pytest.raises(ValueError, match="Commit SHA cannot be empty"):
        vector_store.search(
            db=db,
            repository="owner/project",
            commit_sha="",
            query_embedding=[0.1] * 768,
        )

    db.execute.assert_not_called()


def test_search_rejects_invalid_embedding_dimensions(vector_store):
    db = MagicMock()

    with pytest.raises(ValueError, match="768 embedding dimensions"):
        vector_store.search(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query_embedding=[0.1] * 100,
        )

    db.execute.assert_not_called()


def test_search_rejects_non_numeric_embedding(vector_store):
    db = MagicMock()
    embedding = [0.1] * 768
    embedding[0] = "invalid"

    with pytest.raises(ValueError, match="Embedding values must be numeric"):
        vector_store.search(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query_embedding=embedding,
        )

    db.execute.assert_not_called()


def test_search_rejects_non_finite_embedding(vector_store):
    db = MagicMock()
    embedding = [0.1] * 768
    embedding[0] = float("inf")

    with pytest.raises(ValueError, match="finite numbers"):
        vector_store.search(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query_embedding=embedding,
        )

    db.execute.assert_not_called()


def test_search_returns_empty_list_when_no_matches(vector_store):
    db = MagicMock()
    db.execute.return_value.all.return_value = []

    results = vector_store.search(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        query_embedding=[0.1] * 768,
    )

    assert results == []
    db.execute.assert_called_once()
