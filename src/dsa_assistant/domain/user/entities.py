"""Сущность пользователя."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.common.time import utc_now
from dsa_assistant.domain.user.value_objects import Login, PasswordHash, UserName


@dataclass(slots=True)
class User:
    """Пользователь системы."""

    id: UserId | None
    login: Login
    user_name: UserName
    password_hash: PasswordHash
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        login: Login,
        user_name: UserName,
        password_hash: PasswordHash,
        created_at: datetime | None = None,
    ) -> Self:
        """Создаёт нового пользователя, проставляя время создания."""
        return cls(
            id=None,
            login=login,
            user_name=user_name,
            password_hash=password_hash,
            created_at=created_at if created_at is not None else utc_now(),
        )

    def rename(self, user_name: UserName) -> None:
        """Меняет отображаемое имя пользователя."""
        self.user_name = user_name

    def change_password_hash(self, password_hash: PasswordHash) -> None:
        """Заменяет хэш пароля."""
        self.password_hash = password_hash
