"""Агрегат «Сообщение»: сущность, перечисление, value objects и порт репозитория."""

from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.domain.message.repositories import MessageRepository
from dsa_assistant.domain.message.value_objects import MessageContent

__all__ = [
    "Message",
    "MessageContent",
    "MessageRepository",
    "MessageRole",
]
