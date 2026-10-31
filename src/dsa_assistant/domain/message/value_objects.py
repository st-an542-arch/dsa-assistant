"""Value objects сообщения."""

from dataclasses import dataclass

from dsa_assistant.domain.common.errors import ValidationError


@dataclass(frozen=True, slots=True)
class MessageContent:
    """Текст сообщения: непустой и не состоящий из одних пробелов."""

    value: str

    def __post_init__(self) -> None:
        """Проверяет, что текст сообщения содержит значимые символы."""
        if not self.value.strip():
            raise ValidationError("Текст сообщения не может быть пустым")
