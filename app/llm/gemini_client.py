import logging

from google import genai

from app.config import get_settings

logger = logging.getLogger(__name__)


class GeminiClientError(Exception):
    """Raised when Gemini API requests fail."""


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

    async def generate(
        self,
        prompt: str,
        use_escalation: bool = False,
    ) -> str:
        """Generate a response using the selected Gemini model."""

        model = (
            self.escalation_model
            if use_escalation
            else self.primary_model
        )

        if not model:
            raise GeminiClientError(
                "Selected Gemini model is not configured."
            )

        try:
            response = await self.client.aio.models.generate_content(
                model=model,
                contents=prompt,
            )

            if not response.text:
                raise GeminiClientError(
                    "Gemini returned an empty response."
                )

            return response.text

        except GeminiClientError:
            raise

        except Exception as exc:
            logger.exception(
                "Gemini API request failed using model: %s",
                model,
            )

            raise GeminiClientError(
                f"Gemini request failed: {type(exc).__name__}: {exc}"
            ) from exc