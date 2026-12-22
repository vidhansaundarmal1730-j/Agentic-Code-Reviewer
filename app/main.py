import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes.reviews import router as reviews_router
from app.config import get_settings
from app.logging_config import configure_logging
from app.redis_client import RedisClient

configure_logging()

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application resources during startup and shutdown."""

    if settings.redis_url is None:
        logger.info("Redis is not configured. Skipping Redis startup.")
        yield
        return

    redis_client = RedisClient()

    try:
        if not await redis_client.ping():
            raise RuntimeError("Redis connection failed during application startup.")

        app.state.redis = redis_client
        logger.info("Redis connection established successfully.")

        yield

    finally:
        await redis_client.close()
        logger.info("Redis connection closed.")


app = FastAPI(
    title=settings.app_name,
    description="An agentic AI-powered GitHub pull request code reviewer.",
    version="0.1.0",
    lifespan=lifespan,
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
