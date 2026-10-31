"""Порт репозитория сообщений; реализация появится в infra."""

from typing import Protocol

from dsa_assistant.domain.common.ids import ChatId
from dsa_assistant.domain.message.entities import Message


class MessageRepository(Protocol):
    """Хранилище сообщений."""

    async def add(self, message: Message) -> Message:
        """Сохраняет новое сообщение и возвращает его с назначенным id."""
        ...

    async def list_by_chat(
        self,
        chat_id: ChatId,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Message]:
        """Возвращает сообщения диалога в хронологическом порядке."""
        ...
