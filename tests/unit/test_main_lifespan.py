
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI

import app.main as main_module


@pytest.mark.asyncio
async def test_lifespan_skips_redis_when_not_configured(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(redis_url=None),
    )

    redis_constructor = MagicMock()
    monkeypatch.setattr(
        main_module,
        "RedisClient",
        redis_constructor,
    )

    application = FastAPI()

    async with main_module.lifespan(application):
        assert not hasattr(application.state, "redis")

    redis_constructor.assert_not_called()


@pytest.mark.asyncio
async def test_lifespan_connects_and_closes_redis(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    redis_client = MagicMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_client.close = AsyncMock()

    monkeypatch.setattr(
        main_module,
        "RedisClient",
        MagicMock(return_value=redis_client),
    )

    application = FastAPI()

    async with main_module.lifespan(application):
        assert application.state.redis is redis_client
        redis_client.ping.assert_awaited_once()

    redis_client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_lifespan_raises_when_redis_ping_fails(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    redis_client = MagicMock()
    redis_client.ping = AsyncMock(return_value=False)
    redis_client.close = AsyncMock()

    monkeypatch.setattr(
        main_module,
        "RedisClient",
        MagicMock(return_value=redis_client),
    )

    application = FastAPI()

    with pytest.raises(
        RuntimeError,
        match="Redis connection failed during application startup.",
    ):
        async with main_module.lifespan(application):
            pass

    redis_client.ping.assert_awaited_once()
    redis_client.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_lifespan_closes_redis_when_ping_raises(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    redis_client = MagicMock()
    redis_client.ping = AsyncMock(
        side_effect=ConnectionError("Redis unavailable")
    )
    redis_client.close = AsyncMock()

    monkeypatch.setattr(
        main_module,
        "RedisClient",
        MagicMock(return_value=redis_client),
    )

    application = FastAPI()

    with pytest.raises(ConnectionError, match="Redis unavailable"):
        async with main_module.lifespan(application):
            pass

    redis_client.close.assert_awaited_once()
