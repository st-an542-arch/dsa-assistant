"""Ошибки слоя приложения и их коды для внешних интерфейсов."""

import enum

from dsa_assistant.domain.common.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)


class ErrorCode(enum.StrEnum):
    """Машиночитаемый код ошибки приложения."""

    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    PERMISSION_DENIED = "permission_denied"
    AUTHENTICATION_FAILED = "authentication_failed"
    INVALID_TOKEN = "invalid_token"
    QUEUE_FULL = "queue_full"
    QUEUE_TIMEOUT = "queue_timeout"
    ASSISTANT_UNAVAILABLE = "assistant_unavailable"
    SERVICE_UNAVAILABLE = "service_unavailable"
    INTERNAL_ERROR = "internal_error"


class ApplicationError(Exception):
    """Базовая ошибка слоя приложения."""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR


class AuthenticationError(ApplicationError):
    """Не удалось подтвердить учётные данные пользователя."""

    code = ErrorCode.AUTHENTICATION_FAILED


class InvalidTokenError(ApplicationError):
    """Access-токен отсутствует, повреждён или просрочен."""

    code = ErrorCode.INVALID_TOKEN


class QueueFullError(ApplicationError):
    """Очередь запросов к ассистенту переполнена."""

    code = ErrorCode.QUEUE_FULL


class QueueTimeoutError(ApplicationError):
    """Запрос не дождался свободного слота ассистента."""

    code = ErrorCode.QUEUE_TIMEOUT


class AssistantUnavailableError(ApplicationError):
    """Ассистент не смог обработать запрос или вернуть ответ."""

    code = ErrorCode.ASSISTANT_UNAVAILABLE


class ServiceUnavailableError(ApplicationError):
    """Внешняя зависимость приложения ещё не настроена или недоступна."""

    code = ErrorCode.SERVICE_UNAVAILABLE


class InternalError(ApplicationError):
    """Внутренняя ошибка приложения."""

    code = ErrorCode.INTERNAL_ERROR


def error_code(exc: Exception) -> ErrorCode:
    """Возвращает код для ошибки приложения или доменной ошибки."""
    if isinstance(exc, ApplicationError):
        return exc.code
    if isinstance(exc, ValidationError):
        return ErrorCode.VALIDATION_ERROR
    if isinstance(exc, NotFoundError):
        return ErrorCode.NOT_FOUND
    if isinstance(exc, ConflictError):
        return ErrorCode.CONFLICT
    if isinstance(exc, PermissionDeniedError):
        return ErrorCode.PERMISSION_DENIED
    return ErrorCode.INTERNAL_ERROR
