"""Порт репозитория пользователей; реализация появится в infra."""

from typing import Protocol

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login


class UserRepository(Protocol):
    """Хранилище пользователей."""

    async def add(self, user: User) -> User:
        """Сохраняет нового пользователя и возвращает его с назначенным id."""
        ...

    async def get(self, user_id: UserId) -> User | None:
        """Возвращает пользователя по id или None, если его нет."""
        ...

    async def get_by_login(self, login: Login) -> User | None:
        """Возвращает пользователя по логину или None, если его нет."""
        ...

    async def exists_by_login(self, login: Login) -> bool:
        """Проверяет, занят ли логин."""
        ...

    async def save(self, user: User) -> None:
        """Сохраняет изменения существующего пользователя."""
        ...
