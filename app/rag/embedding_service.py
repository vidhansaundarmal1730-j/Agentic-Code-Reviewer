
import logging

from google import genai
from google.genai import errors, types
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import get_settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class EmbeddingServiceError(Exception):
    """Raised when embedding generation fails."""


def _is_retryable_error(exc: BaseException) -> bool:
    """Return whether an embedding API error is temporary."""

    return (
        isinstance(exc, errors.APIError)
        and exc.code in RETRYABLE_STATUS_CODES
    )


class EmbeddingService:
    """Generate document and query embeddings using Gemini."""

    def __init__(self) -> None:
        settings = get_settings()

        if not settings.gemini_api_key:
            raise ValueError("Gemini API key is not configured.")

        self.client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value()
        )

        self.model = settings.gemini_embedding_model
        self.dimensions = settings.rag_embedding_dimensions

        if self.dimensions <= 0:
            raise ValueError(
                "Embedding dimensions must be greater than zero."
            )

    async def _embed(
        self,
        contents: list[str],
        task_type: str,
    ) -> list[list[float]]:
        """Generate embeddings with bounded retries."""

        if not contents:
            return []

        if any(not content.strip() for content in contents):
            raise ValueError("Embedding inputs cannot be empty.")

        @retry(
            retry=retry_if_exception(_is_retryable_error),
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=4),
            reraise=True,
        )
        async def _generate() -> list[list[float]]:
            response = await self.client.aio.models.embed_content(
                model=self.model,
                contents=contents,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.dimensions,
                ),
            )

            embeddings = response.embeddings

            if not embeddings or len(embeddings) != len(contents):
                raise EmbeddingServiceError(
                    "Gemini returned an unexpected number of embeddings."
                )

            results: list[list[float]] = []

            for embedding in embeddings:
                if not embedding.values:
                    raise EmbeddingServiceError(
                        "Gemini returned an empty embedding."
                    )

                vector = list(embedding.values)

                if len(vector) != self.dimensions:
                    raise EmbeddingServiceError(
                        "Embedding dimension mismatch: "
                        f"expected {self.dimensions}, "
                        f"received {len(vector)}."
                    )

                results.append(vector)

            return results

        try:
            return await _generate()

        except EmbeddingServiceError:
            raise

        except Exception as exc:
            logger.exception("Gemini embedding request failed.")

            raise EmbeddingServiceError(
                f"Embedding generation failed: {type(exc).__name__}"
            ) from exc

    async def embed_documents(
        self,
        documents: list[str],
    ) -> list[list[float]]:
        """Generate embeddings for code chunks."""

        return await self._embed(
            contents=documents,
            task_type="RETRIEVAL_DOCUMENT",
        )

    async def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a retrieval query."""

        if not query.strip():
            raise ValueError("Query cannot be empty.")

        embeddings = await self._embed(
            contents=[query],
            task_type="RETRIEVAL_QUERY",
        )

        return embeddings[0]
