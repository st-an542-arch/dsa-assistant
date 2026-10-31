"""Value objects пользователя: логин, отображаемое имя и хэш пароля."""

import re
from dataclasses import dataclass

from dsa_assistant.domain.common.errors import ValidationError

LOGIN_MIN_LENGTH = 3
LOGIN_MAX_LENGTH = 50
LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")

USER_NAME_MAX_LENGTH = 50

PASSWORD_HASH_MAX_LENGTH = 255


@dataclass(frozen=True, slots=True)
class Login:
    """Логин пользователя: уникальный идентификатор для входа."""

    value: str

    def __post_init__(self) -> None:
        """Нормализует и проверяет логин."""
        normalized = self.value.strip()
        if not LOGIN_MIN_LENGTH <= len(normalized) <= LOGIN_MAX_LENGTH:
            raise ValidationError(
                f"Логин должен содержать от {LOGIN_MIN_LENGTH} "
                f"до {LOGIN_MAX_LENGTH} символов"
            )
        if not LOGIN_PATTERN.fullmatch(normalized):
            raise ValidationError(
                "Логин может содержать только латинские буквы, цифры, "
                "точку, дефис и подчёркивание"
            )
        object.__setattr__(self, "value", normalized)


@dataclass(frozen=True, slots=True)
class UserName:
    """Отображаемое имя пользователя."""

    value: str

    def __post_init__(self) -> None:
        """Нормализует и проверяет имя."""
        normalized = self.value.strip()
        if not normalized:
            raise ValidationError("Имя пользователя не может быть пустым")
        if len(normalized) > USER_NAME_MAX_LENGTH:
            raise ValidationError(
                f"Имя пользователя не должно превышать {USER_NAME_MAX_LENGTH} символов"
            )
        object.__setattr__(self, "value", normalized)


@dataclass(frozen=True, slots=True)
class PasswordHash:
    """Готовый хэш пароля; домен его не вычисляет и не сравнивает."""

    value: str

    def __post_init__(self) -> None:
        """Проверяет, что хэш не пустой и помещается в колонку БД."""
        if not self.value.strip():
            raise ValidationError("Хэш пароля не может быть пустым")
        if len(self.value) > PASSWORD_HASH_MAX_LENGTH:
            raise ValidationError(
                f"Хэш пароля не должен превышать {PASSWORD_HASH_MAX_LENGTH} символов"
            )
