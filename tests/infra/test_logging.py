"""Тесты единого модуля логирования."""

import json
import logging
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest

from dsa_assistant.infra.logging import (
    JsonFormatter,
    RequestIdFilter,
    configure_logging,
    reset_request_id,
    set_request_id,
)

_HANDLER_MARKER = "_dsa_assistant_handler"


def make_record(message: str = "сообщение", **extra: Any) -> logging.LogRecord:
    """Создаёт запись лога с дополнительными полями."""
    record = logging.LogRecord(
        "dsa_assistant.test",
        logging.INFO,
        __file__,
        1,
        message,
        None,
        None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


@pytest.fixture(autouse=True)
def reset_logging() -> Iterator[None]:
    """Удаляет handlers, созданные тестами."""
    yield
    logger = logging.getLogger("dsa_assistant")
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_MARKER, False):
            logger.removeHandler(handler)
            handler.close()


def test_json_formatter_emits_valid_json_with_required_fields() -> None:
    """JSON-формат содержит обязательные поля и extras."""
    record = make_record(
        "запрос",
        event="http_request",
        method="GET",
        path="/health",
        status_code=200,
        duration_ms=1.25,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert datetime.fromisoformat(payload["timestamp"]).tzinfo is not None
    assert payload["level"] == "INFO"
    assert payload["logger"] == "dsa_assistant.test"
    assert payload["message"] == "запрос"
    assert payload["request_id"] == "-"
    assert payload["event"] == "http_request"
    assert payload["method"] == "GET"
    assert payload["path"] == "/health"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] == 1.25


def test_request_id_from_contextvar_gets_into_log() -> None:
    """RequestIdFilter и JSON-формат берут request_id из ContextVar."""
    token = set_request_id("ctx-request")
    try:
        record = make_record()
        RequestIdFilter().filter(record)

        assert record.request_id == "ctx-request"
        assert json.loads(JsonFormatter().format(record))["request_id"] == "ctx-request"
    finally:
        reset_request_id(token)


def test_configure_logging_is_idempotent() -> None:
    """Повторная настройка не добавляет второй handler."""
    configure_logging("INFO", "json", force=True)
    logger = logging.getLogger("dsa_assistant")
    first = [handler for handler in logger.handlers if getattr(handler, _HANDLER_MARKER, False)]
    assert len(first) == 1

    configure_logging("DEBUG", "text")

    second = [handler for handler in logger.handlers if getattr(handler, _HANDLER_MARKER, False)]
    assert second == first
    assert logger.level == logging.DEBUG


def test_force_keeps_foreign_handlers() -> None:
    """force=True удаляет только handlers модуля логирования."""
    logger = logging.getLogger("dsa_assistant")
    foreign = logging.NullHandler()
    logger.addHandler(foreign)

    try:
        configure_logging("INFO", "json", force=True)
        configure_logging("INFO", "json", force=True)

        assert foreign in logger.handlers
        own = [handler for handler in logger.handlers if getattr(handler, _HANDLER_MARKER, False)]
        assert len(own) == 1
    finally:
        logger.removeHandler(foreign)
