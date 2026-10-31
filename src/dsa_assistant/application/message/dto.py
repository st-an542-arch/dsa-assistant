"""DTO и события сценариев работы с сообщениями."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from dsa_assistant.application.common.errors import ErrorCode, InternalError
from dsa_assistant.domain.common.ids import ChatId, MessageId, UserId
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.enums import MessageRole

DEFAULT_MESSAGE_PAGE_SIZE = 50
MAX_MESSAGE_PAGE_SIZE = 100


@dataclass(frozen=True, slots=True)
class MessageView:
    """Данные сообщения для внешнего интерфейса."""

    id: MessageId
    chat_id: ChatId
    role: MessageRole
    content: str
    created_at: datetime
    metadata: Mapping[str, Any]

    @classmethod
    def from_message(cls, message: Message) -> Self:
        """Создаёт представление из доменной сущности с копией metadata."""
        if message.id is None:
            raise InternalError("У сообщения не назначен идентификатор")
        return cls(
            id=message.id,
            chat_id=message.chat_id,
            role=message.role,
            content=message.content.value,
            created_at=message.created_at,
            metadata=dict(message.metadata),
        )


@dataclass(frozen=True, slots=True)
class ListMessagesQuery:
    """Запрос страницы сообщений диалога."""

    actor_id: UserId
    chat_id: ChatId
    limit: int = DEFAULT_MESSAGE_PAGE_SIZE
    offset: int = 0


@dataclass(frozen=True, slots=True)
class SendMessageCommand:
    """Команда отправки сообщения ассистенту."""

    actor_id: UserId
    chat_id: ChatId
    content: str


@dataclass(frozen=True, slots=True)
class MessageQueued:
    """Запрос поставлен в очередь ассистента."""

    position: int


@dataclass(frozen=True, slots=True)
class MessageQueuePositionChanged:
    """Позиция запроса в очереди изменилась."""

    position: int


@dataclass(frozen=True, slots=True)
class MessageGenerationStarted:
    """Ассистент начал обработку запроса."""


@dataclass(frozen=True, slots=True)
class MessageDelta:
    """Очередной фрагмент ответа ассистента."""

    text: str


@dataclass(frozen=True, slots=True)
class MessageCompleted:
    """Ответ получен и пара сообщений сохранена."""

    user_message: MessageView
    assistant_message: MessageView


@dataclass(frozen=True, slots=True)
class MessageFailed:
    """Запрос завершился ошибкой; терминальное событие."""

    code: ErrorCode
    message: str


type SendMessageEvent = (
    MessageQueued
    | MessageQueuePositionChanged
    | MessageGenerationStarted
    | MessageDelta
    | MessageCompleted
    | MessageFailed
)
