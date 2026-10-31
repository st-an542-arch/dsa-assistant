"""DTO сценариев работы с пользователем."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

from dsa_assistant.application.common.errors import InternalError
from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.user.entities import User


@dataclass(frozen=True, slots=True)
class UserProfile:
    """Публичные данные профиля пользователя."""

    id: UserId
    login: str
    user_name: str
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> Self:
        """Создаёт профиль из доменной сущности."""
        if user.id is None:
            raise InternalError("У пользователя не назначен идентификатор")
        return cls(
            id=user.id,
            login=user.login.value,
            user_name=user.user_name.value,
            created_at=user.created_at,
        )


@dataclass(frozen=True, slots=True)
class AuthResult:
    """Результат регистрации или входа."""

    user: UserProfile
    access_token: str


@dataclass(frozen=True, slots=True)
class RegisterUserCommand:
    """Команда регистрации пользователя."""

    login: str
    user_name: str
    password: str


@dataclass(frozen=True, slots=True)
class LoginCommand:
    """Команда входа пользователя."""

    login: str
    password: str


@dataclass(frozen=True, slots=True)
class GetProfileQuery:
    """Запрос профиля текущего пользователя."""

    actor_id: UserId


@dataclass(frozen=True, slots=True)
class UpdateProfileCommand:
    """Команда изменения отображаемого имени."""

    actor_id: UserId
    user_name: str


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    """Команда смены пароля."""

    actor_id: UserId
    current_password: str
    new_password: str
