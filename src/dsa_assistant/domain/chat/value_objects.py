"""Value objects диалога."""

from dataclasses import dataclass
from typing import Self

from dsa_assistant.domain.common.errors import ValidationError

DEFAULT_CHAT_TITLE = "Новый диалог"

CHAT_TITLE_MAX_LENGTH = 255


@dataclass(frozen=True, slots=True)
class ChatTitle:
    """Название диалога."""

    value: str

    def __post_init__(self) -> None:
        """Нормализует и проверяет название."""
        normalized = self.value.strip()
        if not normalized:
            raise ValidationError("Название диалога не может быть пустым")
        if len(normalized) > CHAT_TITLE_MAX_LENGTH:
            raise ValidationError(
                f"Название диалога не должно превышать {CHAT_TITLE_MAX_LENGTH} символов"
            )
        object.__setattr__(self, "value", normalized)

    @classmethod
    def default(cls) -> Self:
        """Возвращает название нового диалога по умолчанию."""
        return cls(DEFAULT_CHAT_TITLE)
