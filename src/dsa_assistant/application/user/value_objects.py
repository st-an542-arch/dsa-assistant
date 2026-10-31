"""Value objects слоя приложения для пользователя."""

from dataclasses import dataclass, field

from dsa_assistant.domain.common.errors import ValidationError

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


@dataclass(frozen=True, slots=True)
class PlainPassword:
    """Пароль в открытом виде, пригодный для хэширования."""

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        """Проверяет, что пароль не пустой и имеет допустимую длину."""
        if not self.value.strip():
            raise ValidationError("Пароль не может быть пустым")
        if not PASSWORD_MIN_LENGTH <= len(self.value) <= PASSWORD_MAX_LENGTH:
            raise ValidationError(
                f"Пароль должен содержать от {PASSWORD_MIN_LENGTH} "
                f"до {PASSWORD_MAX_LENGTH} символов"
            )
