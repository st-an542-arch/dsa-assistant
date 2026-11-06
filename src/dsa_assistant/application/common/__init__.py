"""Общие порты и ошибки слоя приложения."""

from dsa_assistant.application.common.errors import (
    ApplicationError,
    AssistantUnavailableError,
    AuthenticationError,
    ErrorCode,
    InternalError,
    InvalidTokenError,
    QueueFullError,
    QueueTimeoutError,
    ServiceUnavailableError,
    error_code,
)
from dsa_assistant.application.common.security import AccessTokenService, PasswordHasher
from dsa_assistant.application.common.uow import UnitOfWork, UnitOfWorkFactory

__all__ = [
    "AccessTokenService",
    "ApplicationError",
    "AssistantUnavailableError",
    "AuthenticationError",
    "ErrorCode",
    "InternalError",
    "InvalidTokenError",
    "PasswordHasher",
    "QueueFullError",
    "QueueTimeoutError",
    "ServiceUnavailableError",
    "UnitOfWork",
    "UnitOfWorkFactory",
    "error_code",
]
