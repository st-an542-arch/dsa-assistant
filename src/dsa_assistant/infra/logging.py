"""Единая настройка логирования приложения.

Все логгеры создаются через :func:`get_logger`. Формат вывода выбирается
настройкой ``LOG_FORMAT``: ``text`` — для локальной разработки, ``json`` —
для Docker и продакшена.
"""

import json
import logging
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any, Final, Literal

LogFormat = Literal["text", "json"]

_ROOT_LOGGER = "dsa_assistant"
_HANDLER_MARKER = "_dsa_assistant_handler"

_TEXT_FORMAT = "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"

_EXTRA_FIELDS: Final = ("event", "method", "path", "status_code", "duration_ms")

_request_id: ContextVar[str] = ContextVar("request_id", default="-")


def get_logger(name: str) -> logging.Logger:
    """Возвращает логгер приложения."""
    return logging.getLogger(name)


def get_request_id() -> str:
    """Возвращает идентификатор текущего запроса или ``-`` вне запроса."""
    return _request_id.get()


def set_request_id(request_id: str) -> Token[str]:
    """Устанавливает идентификатор текущего запроса."""
    return _request_id.set(request_id)


def reset_request_id(token: Token[str]) -> None:
    """Восстанавливает предыдущий идентификатор запроса."""
    _request_id.reset(token)


class RequestIdFilter(logging.Filter):
    """Добавляет в запись лога ``request_id`` из ContextVar."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "request_id", None):
            record.request_id = get_request_id()
        return True


class JsonFormatter(logging.Formatter):
    """Форматирует запись лога в одну JSON-строку."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or get_request_id(),
        }
        for field in _EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """Человекочитаемый формат с идентификатором запроса и extras."""

    def __init__(self) -> None:
        super().__init__(_TEXT_FORMAT)

    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        extras = [
            f"{field}={getattr(record, field)}"
            for field in _EXTRA_FIELDS
            if getattr(record, field, None) is not None
        ]
        return f"{message} {' '.join(extras)}" if extras else message


def _build_formatter(log_format: LogFormat) -> logging.Formatter:
    if log_format == "json":
        return JsonFormatter()
    return TextFormatter()


def _find_own_handler(logger: logging.Logger) -> logging.Handler | None:
    for handler in logger.handlers:
        if getattr(handler, _HANDLER_MARKER, False):
            return handler
    return None


def configure_logging(level: str, log_format: LogFormat, *, force: bool = False) -> None:
    """Настраивает логирование приложения идемпотентно.

    ``force=True`` удаляет только handlers, созданные этим модулем, и не
    затрагивает handlers pytest, uvicorn и других библиотек.
    """
    logger = logging.getLogger(_ROOT_LOGGER)
    logger.setLevel(level.upper())

    if force:
        for handler in list(logger.handlers):
            if getattr(handler, _HANDLER_MARKER, False):
                logger.removeHandler(handler)
                handler.close()

    formatter = _build_formatter(log_format)
    own_handler = _find_own_handler(logger)
    if own_handler is not None:
        own_handler.setFormatter(formatter)
        return

    handler = logging.StreamHandler(sys.stdout)
    setattr(handler, _HANDLER_MARKER, True)
    handler.setFormatter(formatter)
    handler.addFilter(RequestIdFilter())
    logger.addHandler(handler)
