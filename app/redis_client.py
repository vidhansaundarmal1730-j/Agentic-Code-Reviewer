import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Manage the application's asynchronous Redis connection."""

    def __init__(self) -> None:
        settings = get_settings()

        if settings.redis_url is None:
            raise ValueError("REDIS_URL is not configured.")

        self.client = Redis.from_url(
            settings.redis_url.get_secret_value(),
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )

    async def ping(self) -> bool:
        """Check whether Redis is reachable."""
        try:
            return bool(await self.client.ping())
        except RedisError:
            logger.exception("Redis connection check failed")
            return False

    async def close(self) -> None:
        """Close the Redis connection pool."""
        await self.client.aclose()
