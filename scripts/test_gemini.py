from google import genai

from app.config import get_settings


def main():
    settings = get_settings()

    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value()
    )

    for model in [
        settings.gemini_primary_model,
        settings.gemini_escalation_model,
    ]:
        print(f"\nTesting model: {model}")

        try:
            response = client.models.generate_content(
                model=model,
                contents="Reply with exactly: MODEL WORKING",
            )

            print("SUCCESS:", response.text)

        except Exception as exc:
            print("FAILED:", type(exc).__name__, str(exc)[:300])


if __name__ == "__main__":
    main()