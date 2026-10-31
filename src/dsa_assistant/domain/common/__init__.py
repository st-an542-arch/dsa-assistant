"""Общие примитивы домена: ошибки, идентификаторы и работа со временем."""

from dsa_assistant.domain.common.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from dsa_assistant.domain.common.ids import ChatId, MessageId, UserId
from dsa_assistant.domain.common.time import utc_now

__all__ = [
    "ChatId",
    "ConflictError",
    "DomainError",
    "MessageId",
    "NotFoundError",
    "PermissionDeniedError",
    "UserId",
    "ValidationError",
    "utc_now",
]
