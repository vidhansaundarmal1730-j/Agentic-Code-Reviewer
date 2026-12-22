from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.genai import errors

from app.llm.gemini_client import (
    GeminiClient,
    GeminiClientError,
)


@pytest.fixture
def mock_gemini(monkeypatch):
    monkeypatch.setattr(
        "app.llm.gemini_client.get_settings",
        lambda: SimpleNamespace(
            gemini_api_key=SimpleNamespace(
                get_secret_value=lambda: "test-api-key"
            ),
            gemini_primary_model="gemini-test-primary",
            gemini_escalation_model="gemini-test-escalation",
        ),
    )

    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(
            text="Test Gemini response"
        )
    )

    monkeypatch.setattr(
        "app.llm.gemini_client.genai.Client",
        lambda **kwargs: mock_client,
    )

    return mock_client


def test_gemini_client_initialization(mock_gemini):
    client = GeminiClient()

    assert client.primary_model == "gemini-test-primary"
    assert client.escalation_model == "gemini-test-escalation"


@pytest.mark.asyncio
async def test_generate_primary_model(mock_gemini):
    client = GeminiClient()

    result = await client.generate("Review this code")

    assert result == "Test Gemini response"

    mock_gemini.aio.models.generate_content.assert_awaited_once_with(
        model="gemini-test-primary",
        contents="Review this code",
    )


@pytest.mark.asyncio
async def test_generate_escalation_model(mock_gemini):
    client = GeminiClient()

    await client.generate(
        "Review complex code",
        use_escalation=True,
    )

    mock_gemini.aio.models.generate_content.assert_awaited_once_with(
        model="gemini-test-escalation",
        contents="Review complex code",
    )


@pytest.mark.asyncio
async def test_generate_empty_response(mock_gemini):
    mock_gemini.aio.models.generate_content.return_value = (
        SimpleNamespace(text=None)
    )

    client = GeminiClient()

    with pytest.raises(
        GeminiClientError,
        match="empty response",
    ):
        await client.generate("Review this code")


@pytest.mark.asyncio
async def test_generate_api_error(mock_gemini):
    mock_gemini.aio.models.generate_content.side_effect = (
        RuntimeError("API unavailable")
    )

    client = GeminiClient()

    with pytest.raises(
        GeminiClientError,
        match="Gemini request failed",
    ):
        await client.generate("Review this code")


@pytest.mark.asyncio
async def test_generate_retries_503_then_succeeds(mock_gemini):
    mock_gemini.aio.models.generate_content.side_effect = [
        errors.ServerError(
            503,
            {"error": {"message": "Temporarily unavailable"}},
        ),
        SimpleNamespace(text="Recovered response"),
    ]

    client = GeminiClient()

    result = await client.generate("Review this code")

    assert result == "Recovered response"
    assert mock_gemini.aio.models.generate_content.await_count == 2

    calls = mock_gemini.aio.models.generate_content.await_args_list
    assert all(
        call.kwargs["model"] == "gemini-test-primary"
        for call in calls
    )


@pytest.mark.asyncio
async def test_generate_falls_back_after_three_primary_503_attempts(
    mock_gemini,
):
    mock_gemini.aio.models.generate_content.side_effect = [
        errors.ServerError(
            503,
            {"error": {"message": "Primary temporarily unavailable"}},
        ),
        errors.ServerError(
            503,
            {"error": {"message": "Primary temporarily unavailable"}},
        ),
        errors.ServerError(
            503,
            {"error": {"message": "Primary temporarily unavailable"}},
        ),
        SimpleNamespace(text="Backup model response"),
    ]

    client = GeminiClient()

    result = await client.generate("Review this code")

    assert result == "Backup model response"
    assert mock_gemini.aio.models.generate_content.await_count == 4

    calls = mock_gemini.aio.models.generate_content.await_args_list

    assert [
        call.kwargs["model"] for call in calls
    ] == [
        "gemini-test-primary",
        "gemini-test-primary",
        "gemini-test-primary",
        "gemini-test-escalation",
    ]


@pytest.mark.asyncio
async def test_generate_fails_when_both_models_return_503(mock_gemini):
    mock_gemini.aio.models.generate_content.side_effect = [
        errors.ServerError(
            503,
            {"error": {"message": "Temporarily unavailable"}},
        )
        for _ in range(6)
    ]

    client = GeminiClient()

    with pytest.raises(
        GeminiClientError,
        match="Both Gemini models failed",
    ):
        await client.generate("Review this code")

    assert mock_gemini.aio.models.generate_content.await_count == 6

    calls = mock_gemini.aio.models.generate_content.await_args_list

    assert [
        call.kwargs["model"] for call in calls
    ] == [
        "gemini-test-primary",
        "gemini-test-primary",
        "gemini-test-primary",
        "gemini-test-escalation",
        "gemini-test-escalation",
        "gemini-test-escalation",
    ]


@pytest.mark.asyncio
async def test_generate_does_not_retry_401(mock_gemini):
    mock_gemini.aio.models.generate_content.side_effect = (
        errors.ClientError(
            401,
            {"error": {"message": "Unauthenticated"}},
        )
    )

    client = GeminiClient()

    with pytest.raises(
        GeminiClientError,
        match="Gemini request failed",
    ):
        await client.generate("Review this code")

    assert mock_gemini.aio.models.generate_content.await_count == 1
