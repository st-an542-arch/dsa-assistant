"""Сценарий получения сообщений диалога."""

from dsa_assistant.application.chat.access import get_owned_chat
from dsa_assistant.application.common.uow import UnitOfWorkFactory
from dsa_assistant.application.message.dto import (
    DEFAULT_MESSAGE_PAGE_SIZE,
    MAX_MESSAGE_PAGE_SIZE,
    ListMessagesQuery,
    MessageView,
)
from dsa_assistant.domain.common.errors import ValidationError

__all__ = [
    "DEFAULT_MESSAGE_PAGE_SIZE",
    "MAX_MESSAGE_PAGE_SIZE",
    "ListMessages",
]


class ListMessages:
    """Возвращает страницу сообщений диалога."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, query: ListMessagesQuery) -> list[MessageView]:
        """Проверяет параметры страницы и принадлежность диалога."""
        if not 1 <= query.limit <= MAX_MESSAGE_PAGE_SIZE:
            raise ValidationError(f"Лимит должен быть от 1 до {MAX_MESSAGE_PAGE_SIZE}")
        if query.offset < 0:
            raise ValidationError("Смещение не может быть отрицательным")

        async with self._uow_factory() as uow:
            await get_owned_chat(uow.chats, query.actor_id, query.chat_id)
            messages = await uow.messages.list_by_chat(
                query.chat_id,
                limit=query.limit,
                offset=query.offset,
            )

        return [MessageView.from_message(message) for message in messages]
