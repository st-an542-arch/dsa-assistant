"""Порты проверки готовности приложения."""

from typing import Protocol


class DatabasePing(Protocol):
    """Асинхронная проверка доступности базы данных."""

    async def __call__(self) -> None: ...
