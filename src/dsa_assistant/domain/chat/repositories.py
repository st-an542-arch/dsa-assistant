"""Порт репозитория диалогов; реализация появится в infra."""

from datetime import datetime
from typing import Protocol

from dsa_assistant.domain.chat.entities import Chat, DeletedChat
from dsa_assistant.domain.common.ids import ChatId, UserId


class ChatRepository(Protocol):
    """Хранилище диалогов."""

    async def add(self, chat: Chat) -> Chat:
        """Сохраняет новый диалог и возвращает его с назначенным id."""
        ...

    async def get(self, chat_id: ChatId) -> Chat | None:
        """Возвращает диалог по id или None, если его нет."""
        ...

    async def list_by_user(self, user_id: UserId) -> list[Chat]:
        """Возвращает диалоги пользователя, начиная с самых новых."""
        ...

    async def save(self, chat: Chat) -> None:
        """Сохраняет изменения существующего диалога."""
        ...

    async def delete(self, chat_id: ChatId, *, now: datetime) -> None:
        """Помещает диалог в корзину, сохраняя его сообщения."""
        ...

    async def list_deleted(self, user_id: UserId) -> list[DeletedChat]:
        """Возвращает удалённые диалоги пользователя, начиная с последних."""
        ...

    async def restore(self, chat_id: ChatId, user_id: UserId) -> Chat | None:
        """Возвращает удалённый диалог пользователя вместе с сообщениями."""
        ...

    async def purge_deleted(self, before: datetime) -> int:
        """Окончательно удаляет диалоги, удалённые раньше указанного момента."""
        ...
