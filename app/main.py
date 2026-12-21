
from fastapi import FastAPI

from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="An agentic AI-powered GitHub pull request code reviewer.",
    version="0.1.0",
)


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
