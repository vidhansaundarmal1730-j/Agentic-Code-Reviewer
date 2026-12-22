import logging

from google import genai
from google.genai import errors
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import get_settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class GeminiClientError(Exception):
    """Raised when Gemini API requests fail."""


def _is_retryable_error(exc: BaseException) -> bool:
    """Return whether a Gemini API error is temporary."""

    return (
        isinstance(exc, errors.APIError)
        and exc.code in RETRYABLE_STATUS_CODES
    )


class GeminiClient:
    """Client for interacting with Gemini models."""

    def __init__(self) -> None:
        settings = get_settings()

        if not settings.gemini_api_key:
            raise ValueError("Gemini API key is not configured.")

        self.client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value()
        )

        self.primary_model = settings.gemini_primary_model
        self.escalation_model = (
            settings.gemini_escalation_model
            or settings.gemini_primary_model
        )

        if not self.primary_model:
            raise ValueError("Gemini primary model is not configured.")

    async def _generate_with_retries(
        self,
        prompt: str,
        model: str,
    ) -> str:
        """Generate a response with bounded retries for temporary failures."""

        @retry(
            retry=retry_if_exception(_is_retryable_error),
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=4),
            reraise=True,
        )
        async def _generate() -> str:
            response = await self.client.aio.models.generate_content(
                model=model,
                contents=prompt,
            )

            if not response.text:
                raise GeminiClientError(
                    "Gemini returned an empty response."
                )

            return response.text

        return await _generate()

    async def generate(
        self,
        prompt: str,
        use_escalation: bool = False,
    ) -> str:
        """Generate using the primary model and automatically escalate."""

        if use_escalation:
            if not self.escalation_model:
                raise GeminiClientError(
                    "Escalation Gemini model is not configured."
                )

            try:
                return await self._generate_with_retries(
                    prompt,
                    self.escalation_model,
                )
            except Exception as exc:
                logger.exception(
                    "Gemini escalation model failed: %s",
                    self.escalation_model,
                )
                raise GeminiClientError(
                    f"Gemini escalation request failed: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        if not self.primary_model:
            raise GeminiClientError(
                "Primary Gemini model is not configured."
            )

        try:
            return await self._generate_with_retries(
                prompt,
                self.primary_model,
            )

        except Exception as primary_exc:
            if (
                not _is_retryable_error(primary_exc)
                or not self.escalation_model
                or self.escalation_model == self.primary_model
            ):
                logger.exception(
                    "Gemini primary model failed: %s",
                    self.primary_model,
                )
                raise GeminiClientError(
                    f"Gemini request failed: "
                    f"{type(primary_exc).__name__}: {primary_exc}"
                ) from primary_exc

            logger.warning(
                "Primary Gemini model %s failed after retries. "
                "Switching to escalation model %s.",
                self.primary_model,
                self.escalation_model,
            )

            try:
                return await self._generate_with_retries(
                    prompt,
                    self.escalation_model,
                )

            except Exception as escalation_exc:
                logger.exception(
                    "Gemini escalation model failed: %s",
                    self.escalation_model,
                )
                raise GeminiClientError(
                    "Both Gemini models failed. "
                    f"Primary error: {primary_exc}. "
                    f"Escalation error: {escalation_exc}"
                ) from escalation_exc
