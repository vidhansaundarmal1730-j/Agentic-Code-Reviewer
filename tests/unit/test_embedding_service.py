
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.rag.embedding_service import (
    EmbeddingService,
    EmbeddingServiceError,
)


@pytest.fixture
def service():
    with patch("app.rag.embedding_service.get_settings") as mock_settings:
        settings = MagicMock()
        settings.gemini_api_key.get_secret_value.return_value = "fake-key"
        settings.gemini_embedding_model = "gemini-embedding-001"
        settings.rag_embedding_dimensions = 768
        mock_settings.return_value = settings

        with patch("app.rag.embedding_service.genai.Client"):
            yield EmbeddingService()


@pytest.mark.asyncio
async def test_embed_documents_returns_vectors(service):
    service.client.aio.models.embed_content = AsyncMock(
        return_value=MagicMock(
            embeddings=[
                MagicMock(values=[0.1] * 768),
                MagicMock(values=[0.2] * 768),
            ]
        )
    )

    result = await service.embed_documents(["code one", "code two"])

    assert len(result) == 2
    assert len(result[0]) == 768
    assert len(result[1]) == 768

    call_config = (
        service.client.aio.models.embed_content.call_args.kwargs["config"]
    )
    assert call_config.task_type == "RETRIEVAL_DOCUMENT"


@pytest.mark.asyncio
async def test_embed_query_returns_one_vector(service):
    service.client.aio.models.embed_content = AsyncMock(
        return_value=MagicMock(
            embeddings=[MagicMock(values=[0.3] * 768)]
        )
    )

    result = await service.embed_query("Find authentication bugs")

    assert len(result) == 768

    call_config = (
        service.client.aio.models.embed_content.call_args.kwargs["config"]
    )
    assert call_config.task_type == "RETRIEVAL_QUERY"


@pytest.mark.asyncio
async def test_empty_documents_return_empty_list(service):
    result = await service.embed_documents([])

    assert result == []


@pytest.mark.asyncio
async def test_empty_query_raises_error(service):
    with pytest.raises(ValueError, match="Query cannot be empty"):
        await service.embed_query("   ")


@pytest.mark.asyncio
async def test_dimension_mismatch_raises_error(service):
    service.client.aio.models.embed_content = AsyncMock(
        return_value=MagicMock(
            embeddings=[MagicMock(values=[0.1] * 100)]
        )
    )

    with pytest.raises(
        EmbeddingServiceError,
        match="Embedding dimension mismatch",
    ):
        await service.embed_documents(["sample code"])
