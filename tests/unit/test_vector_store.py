from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.rag.code_chunker import CodeChunk
from app.rag.vector_store import VectorStore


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


@pytest.fixture
def vector_store():
    return VectorStore()


def test_add_chunks_inserts_records(vector_store, sample_chunk):
    db = MagicMock()
    db.execute.return_value.rowcount = 1

    inserted = vector_store.add_chunks(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        file_path="auth.py",
        chunks=[sample_chunk],
        embeddings=[[0.1] * 768],
    )

    assert inserted == 1
    db.execute.assert_called_once()
    db.commit.assert_called_once()
    db.rollback.assert_not_called()

    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "ON CONFLICT ON CONSTRAINT uq_code_chunks_identity" in sql
    assert "DO NOTHING" in sql


def test_add_chunks_skips_duplicates(vector_store, sample_chunk):
    db = MagicMock()
    db.execute.return_value.rowcount = 0

    inserted = vector_store.add_chunks(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        file_path="auth.py",
        chunks=[sample_chunk],
        embeddings=[[0.1] * 768],
    )

    assert inserted == 0
    db.commit.assert_called_once()


def test_add_chunks_rejects_mismatched_embeddings(
    vector_store,
    sample_chunk,
):
    db = MagicMock()

    with pytest.raises(ValueError, match="number of chunks"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[],
        )

    db.execute.assert_not_called()


def test_add_chunks_rejects_invalid_dimensions(
    vector_store,
    sample_chunk,
):
    db = MagicMock()

    with pytest.raises(ValueError, match="768 embedding dimensions"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[[0.1] * 100],
        )

    db.execute.assert_not_called()


def test_add_chunks_rejects_non_finite_values(
    vector_store,
    sample_chunk,
):
    db = MagicMock()
    invalid_embedding = [0.1] * 768
    invalid_embedding[0] = float("nan")

    with pytest.raises(ValueError, match="finite numbers"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[invalid_embedding],
        )

    db.execute.assert_not_called()


def test_add_chunks_rolls_back_on_database_error(
    vector_store,
    sample_chunk,
):
    db = MagicMock()
    db.execute.side_effect = RuntimeError("Database unavailable")

    with pytest.raises(RuntimeError, match="Database unavailable"):
        vector_store.add_chunks(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            file_path="auth.py",
            chunks=[sample_chunk],
            embeddings=[[0.1] * 768],
        )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_search_returns_similarity_results(vector_store):
    db = MagicMock()
    stored_chunk = MagicMock()
    db.execute.return_value.all.return_value = [
        (stored_chunk, 0.2),
    ]

    results = vector_store.search(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        query_embedding=[0.1] * 768,
        top_k=5,
    )

    assert len(results) == 1
    assert results[0].code_chunk is stored_chunk
    assert results[0].similarity_score == pytest.approx(0.8)


def test_search_is_scoped_to_repository_and_commit(vector_store):
    db = MagicMock()
    db.execute.return_value.all.return_value = []

    vector_store.search(
        db=db,
        repository="owner/project",
        commit_sha="b" * 40,
        query_embedding=[0.1] * 768,
        top_k=3,
    )

    statement = db.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "code_chunks.repository" in sql
    assert "code_chunks.commit_sha" in sql
    assert "<=>" in sql
    assert "LIMIT" in sql

    assert "owner/project" in compiled.params.values()
    assert "b" * 40 in compiled.params.values()


def test_search_rejects_invalid_top_k(vector_store):
    db = MagicMock()

    with pytest.raises(ValueError, match="top_k"):
        vector_store.search(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query_embedding=[0.1] * 768,
            top_k=0,
        )

    db.execute.assert_not_called()
