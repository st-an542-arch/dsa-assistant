"""Доменный слой: сущности, value objects, ошибки и порты репозиториев.

Не зависит от фреймворков, ORM и базы данных.
"""

from dsa_assistant.domain.chat import Chat, ChatRepository, ChatTitle
from dsa_assistant.domain.common import (
    ChatId,
    ConflictError,
    DomainError,
    MessageId,
    NotFoundError,
    PermissionDeniedError,
    UserId,
    ValidationError,
    utc_now,
)
from dsa_assistant.domain.message import (
    Message,
    MessageContent,
    MessageRepository,
    MessageRole,
)
from dsa_assistant.domain.user import (
    Login,
    PasswordHash,
    User,
    UserName,
    UserRepository,
)

__all__ = [
    "Chat",
    "ChatId",
    "ChatRepository",
    "ChatTitle",
    "ConflictError",
    "DomainError",
    "Login",
    "Message",
    "MessageContent",
    "MessageId",
    "MessageRepository",
    "MessageRole",
    "NotFoundError",
    "PasswordHash",
    "PermissionDeniedError",
    "User",
    "UserId",
    "UserName",
    "UserRepository",
    "ValidationError",
    "utc_now",
]
