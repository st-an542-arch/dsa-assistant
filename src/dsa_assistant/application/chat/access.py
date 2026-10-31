"""Проверка доступа к диалогу."""

from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.repositories import ChatRepository
from dsa_assistant.domain.common.errors import NotFoundError
from dsa_assistant.domain.common.ids import ChatId, UserId


async def get_owned_chat(
    chats: ChatRepository,
    actor_id: UserId,
    chat_id: ChatId,
) -> Chat:
    """Возвращает диалог пользователя или бросает NotFoundError.

    Чужие и несуществующие диалоги неразличимы для вызывающей стороны.
    """
    chat = await chats.get(chat_id)
    if chat is None or chat.user_id != actor_id:
        raise NotFoundError("Диалог не найден")
    return chat
