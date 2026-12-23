
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.exceptions import RedisError

import app.redis_client as redis_client_module
from app.redis_client import RedisClient


@pytest.fixture
def mock_settings(monkeypatch):
    """Provide mocked application settings."""

    settings = MagicMock()
    settings.redis_url.get_secret_value.return_value = (
        "redis://localhost:6379/0"
    )

    monkeypatch.setattr(
        redis_client_module,
        "get_settings",
        lambda: settings,
    )

    return settings


@pytest.fixture
def mock_redis(monkeypatch):
    """Mock Redis.from_url and return a Redis client mock."""

    redis = MagicMock()
    redis.ping = AsyncMock(return_value=True)
    redis.aclose = AsyncMock()

    from_url = MagicMock(return_value=redis)

    monkeypatch.setattr(
        redis_client_module.Redis,
        "from_url",
        from_url,
    )

    return redis, from_url


def test_redis_client_initialization(
    mock_settings,
    mock_redis,
):
    redis, from_url = mock_redis

    client = RedisClient()

    assert client.client is redis

    from_url.assert_called_once_with(
        "redis://localhost:6379/0",
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=30,
    )


def test_redis_client_raises_error_when_url_missing(
    monkeypatch,
):
    settings = MagicMock()
    settings.redis_url = None

    monkeypatch.setattr(
        redis_client_module,
        "get_settings",
        lambda: settings,
    )

    with pytest.raises(
        ValueError,
        match="REDIS_URL is not configured",
    ):
        RedisClient()


@pytest.mark.asyncio
async def test_ping_returns_true_when_redis_is_available(
    mock_settings,
    mock_redis,
):
    redis, _ = mock_redis
    redis.ping = AsyncMock(return_value=True)

    client = RedisClient()

    result = await client.ping()

    assert result is True
    redis.ping.assert_awaited_once()


@pytest.mark.asyncio
async def test_ping_returns_false_when_redis_returns_false(
    mock_settings,
    mock_redis,
):
    redis, _ = mock_redis
    redis.ping = AsyncMock(return_value=False)

    client = RedisClient()

    result = await client.ping()

    assert result is False
    redis.ping.assert_awaited_once()


@pytest.mark.asyncio
async def test_ping_handles_redis_error(
    mock_settings,
    mock_redis,
):
    redis, _ = mock_redis

    redis.ping = AsyncMock(
        side_effect=RedisError("Redis connection failed")
    )

    client = RedisClient()

    result = await client.ping()

    assert result is False
    redis.ping.assert_awaited_once()


@pytest.mark.asyncio
async def test_close_closes_redis_connection(
    mock_settings,
    mock_redis,
):
    redis, _ = mock_redis

    client = RedisClient()

    await client.close()

    redis.aclose.assert_awaited_once()
