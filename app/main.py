from fastapi import FastAPI

from app.api.routes.reviews import router as reviews_router
from app.config import get_settings
from app.logging_config import configure_logging

configure_logging()

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="An agentic AI-powered GitHub pull request code reviewer.",
    version="0.1.0",
)

app.include_router(reviews_router)


@app.get("/")
async def root() -> dict[str, str]:
    """Return basic API information."""
    return {
        "message": "Welcome to Agentic Code Reviewer",
        "status": "running",
        "environment": settings.app_env,
    }


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Check whether the API is running."""
    return {
        "status": "healthy",
        "service": "agentic-code-reviewer",
    }
