"""Асинхронное подключение к базе данных: движок и фабрика сессий."""

import asyncio
from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from dsa_assistant.settings import get_settings


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Создаёт (и кэширует) асинхронный движок SQLAlchemy."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Фабрика асинхронных сессий."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI-зависимость: сессия БД на время запроса."""
    async with get_session_factory()() as session:
        yield session


async def ping_database() -> None:
    """Проверяет доступность БД запросом ``SELECT 1`` с таймаутом 2 секунды."""
    async with asyncio.timeout(2):
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
