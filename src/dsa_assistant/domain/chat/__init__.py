"""Агрегат «Диалог»: сущность, value objects и порт репозитория."""

from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.repositories import ChatRepository
from dsa_assistant.domain.chat.value_objects import DEFAULT_CHAT_TITLE, ChatTitle

__all__ = [
    "DEFAULT_CHAT_TITLE",
    "Chat",
    "ChatRepository",
    "ChatTitle",
]
