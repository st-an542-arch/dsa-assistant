"""Сценарии работы с диалогами."""

from dsa_assistant.application.chat.access import get_owned_chat
from dsa_assistant.application.chat.dto import (
    ChatView,
    CreateChatCommand,
    DeleteChatCommand,
    GetChatQuery,
    ListChatsQuery,
    RenameChatCommand,
)
from dsa_assistant.application.common.uow import UnitOfWorkFactory
from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.value_objects import ChatTitle


class CreateChat:
    """Создаёт новый диалог пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, command: CreateChatCommand) -> ChatView:
        """Создаёт диалог с указанным или стандартным названием."""
        title = ChatTitle(command.title) if command.title is not None else None

        async with self._uow_factory() as uow:
            chat = await uow.chats.add(Chat.create(user_id=command.actor_id, title=title))
            await uow.commit()

        return ChatView.from_chat(chat)


class ListChats:
    """Возвращает диалоги пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, query: ListChatsQuery) -> list[ChatView]:
        """Загружает диалоги в порядке, заданном репозиторием."""
        async with self._uow_factory() as uow:
            chats = await uow.chats.list_by_user(query.actor_id)

        return [ChatView.from_chat(chat) for chat in chats]


class GetChat:
    """Возвращает один диалог пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, query: GetChatQuery) -> ChatView:
        """Загружает диалог, проверяя его принадлежность пользователю."""
        async with self._uow_factory() as uow:
            chat = await get_owned_chat(uow.chats, query.actor_id, query.chat_id)

        return ChatView.from_chat(chat)


class RenameChat:
    """Переименовывает диалог пользователя."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, command: RenameChatCommand) -> ChatView:
        """Меняет название диалога."""
        async with self._uow_factory() as uow:
            chat = await get_owned_chat(uow.chats, command.actor_id, command.chat_id)
            chat.rename(ChatTitle(command.title))
            await uow.chats.save(chat)
            await uow.commit()

        return ChatView.from_chat(chat)


class DeleteChat:
    """Удаляет диалог пользователя вместе с сообщениями."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def __call__(self, command: DeleteChatCommand) -> None:
        """Удаляет диалог после проверки его принадлежности пользователю."""
        async with self._uow_factory() as uow:
            await get_owned_chat(uow.chats, command.actor_id, command.chat_id)
            await uow.chats.delete(command.chat_id)
            await uow.commit()
