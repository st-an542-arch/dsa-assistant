"""DTO сценариев работы с диалогами."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

from dsa_assistant.application.common.errors import InternalError
from dsa_assistant.domain.chat.entities import Chat, DeletedChat
from dsa_assistant.domain.common.ids import ChatId, UserId


@dataclass(frozen=True, slots=True)
class ChatView:
    """Данные диалога для внешнего интерфейса."""

    id: ChatId
    title: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_chat(cls, chat: Chat) -> Self:
        """Создаёт представление из доменной сущности."""
        if chat.id is None:
            raise InternalError("У диалога не назначен идентификатор")
        return cls(
            id=chat.id,
            title=chat.title.value,
            created_at=chat.created_at,
            updated_at=chat.updated_at,
        )


@dataclass(frozen=True, slots=True)
class CreateChatCommand:
    """Команда создания диалога."""

    actor_id: UserId
    title: str | None = None


@dataclass(frozen=True, slots=True)
class ListChatsQuery:
    """Запрос списка диалогов пользователя."""

    actor_id: UserId


@dataclass(frozen=True, slots=True)
class GetChatQuery:
    """Запрос одного диалога."""

    actor_id: UserId
    chat_id: ChatId


@dataclass(frozen=True, slots=True)
class RenameChatCommand:
    """Команда переименования диалога."""

    actor_id: UserId
    chat_id: ChatId
    title: str


@dataclass(frozen=True, slots=True)
class DeleteChatCommand:
    """Команда удаления диалога."""

    actor_id: UserId
    chat_id: ChatId


@dataclass(frozen=True, slots=True)
class RestoreChatCommand:
    """Команда восстановления удалённого диалога."""

    actor_id: UserId
    chat_id: ChatId


@dataclass(frozen=True, slots=True)
class ListTrashQuery:
    """Запрос корзины удалённых диалогов."""

    actor_id: UserId


@dataclass(frozen=True, slots=True)
class PurgeTrashCommand:
    """Команда окончательного удаления старых диалогов из корзины."""

    before: datetime


@dataclass(frozen=True, slots=True)
class TrashChatView:
    """Удалённый диалог для отображения в корзине."""

    id: ChatId
    title: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime

    @classmethod
    def from_deleted(cls, deleted: DeletedChat) -> Self:
        """Создаёт представление по удалённому диалогу."""
        if deleted.chat.id is None:
            raise InternalError("У диалога не назначен идентификатор")
        return cls(
            id=deleted.chat.id,
            title=deleted.chat.title.value,
            created_at=deleted.chat.created_at,
            updated_at=deleted.chat.updated_at,
            deleted_at=deleted.deleted_at,
        )
