"""Перечисления агрегата «Сообщение»."""

import enum


class MessageRole(enum.StrEnum):
    """Роль автора сообщения в диалоге."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
