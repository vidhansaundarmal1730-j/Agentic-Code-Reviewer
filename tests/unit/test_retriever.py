from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.rag.retriever import CodeRetriever


@pytest.fixture
def embedding_service():
    service = SimpleNamespace(
        embed_query=AsyncMock(return_value=[0.1] * 768)
    )
    return service


@pytest.fixture
def vector_store():
    return MagicMock()


@pytest.fixture
def retriever(embedding_service, vector_store):
    return CodeRetriever(
        embedding_service=embedding_service,
        vector_store=vector_store,
    )


@pytest.mark.asyncio
async def test_retrieve_generates_query_embedding(
    retriever,
    embedding_service,
    vector_store,
):
    db = MagicMock()
    vector_store.search.return_value = []

    await retriever.retrieve(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        query="Find SQL injection vulnerabilities",
    )

    embedding_service.embed_query.assert_awaited_once_with(
        "Find SQL injection vulnerabilities"
    )

    vector_store.search.assert_called_once()


@pytest.mark.asyncio
async def test_retrieve_returns_matching_chunks(
    retriever,
    vector_store,
):
    db = MagicMock()
    expected_results = [MagicMock(), MagicMock()]
    vector_store.search.return_value = expected_results

    results = await retriever.retrieve(
        db=db,
        repository="owner/project",
        commit_sha="a" * 40,
        query="Find authentication logic",
        top_k=2,
    )

    assert results == expected_results
    assert len(results) == 2


@pytest.mark.asyncio
async def test_retrieve_passes_repository_and_commit_scope(
    retriever,
    vector_store,
):
    db = MagicMock()
    commit_sha = "b" * 40

    await retriever.retrieve(
        db=db,
        repository="owner/project",
        commit_sha=commit_sha,
        query="Find database queries",
        top_k=3,
    )

    call_args = vector_store.search.call_args.kwargs

    assert call_args["repository"] == "owner/project"
    assert call_args["commit_sha"] == commit_sha
    assert call_args["top_k"] == 3
    assert len(call_args["query_embedding"]) == 768


@pytest.mark.asyncio
async def test_retrieve_rejects_empty_query(
    retriever,
    vector_store,
    embedding_service,
):
    db = MagicMock()

    with pytest.raises(
        ValueError,
        match="Retrieval query cannot be empty",
    ):
        await retriever.retrieve(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query="   ",
        )

    embedding_service.embed_query.assert_not_awaited()
    vector_store.search.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_rejects_invalid_top_k(
    retriever,
    vector_store,
    embedding_service,
):
    db = MagicMock()

    with pytest.raises(ValueError, match="top_k"):
        await retriever.retrieve(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query="Find security issues",
            top_k=0,
        )

    embedding_service.embed_query.assert_not_awaited()
    vector_store.search.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_propagates_embedding_failure(
    retriever,
    embedding_service,
    vector_store,
):
    db = MagicMock()
    embedding_service.embed_query.side_effect = RuntimeError(
        "Embedding API unavailable"
    )

    with pytest.raises(RuntimeError, match="Embedding API unavailable"):
        await retriever.retrieve(
            db=db,
            repository="owner/project",
            commit_sha="a" * 40,
            query="Find authentication bugs",
        )

    vector_store.search.assert_not_called()
