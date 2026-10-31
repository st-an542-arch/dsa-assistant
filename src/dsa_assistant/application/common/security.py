"""Порты хэширования паролей и работы с access-токенами."""

from typing import Protocol

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.user.value_objects import PasswordHash


class PasswordHasher(Protocol):
    """Хэширует пароли и проверяет их без раскрытия исходного значения."""

    async def hash(self, password: str) -> PasswordHash:
        """Возвращает хэш пароля."""
        ...

    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        """Проверяет пароль по хэшу; для некорректного пароля возвращает False."""
        ...


class AccessTokenService(Protocol):
    """Выпускает и проверяет access-токены пользователя."""

    def issue(self, user_id: UserId) -> str:
        """Выпускает access-токен для пользователя."""
        ...

    def verify(self, token: str) -> UserId:
        """Возвращает пользователя токена или бросает InvalidTokenError."""
        ...
