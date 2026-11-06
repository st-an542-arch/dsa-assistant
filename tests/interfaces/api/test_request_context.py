"""Тесты идентификатора запроса и access-log."""

import logging
import re

import pytest
from fastapi.testclient import TestClient

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def test_response_contains_generated_request_id(client: TestClient) -> None:
    """Каждый ответ получает сгенерированный X-Request-ID."""
    response = client.get("/health")

    request_id = response.headers["x-request-id"]
    assert _REQUEST_ID_PATTERN.fullmatch(request_id)
    assert len(request_id) == 32


def test_valid_request_id_is_preserved(client: TestClient) -> None:
    """Валидный входящий X-Request-ID возвращается без изменений."""
    response = client.get("/health", headers={"X-Request-ID": "client-request_1.2"})

    assert response.headers["x-request-id"] == "client-request_1.2"


@pytest.mark.parametrize("value", ["bad id!", "x" * 65, ""])
def test_invalid_request_id_is_replaced(client: TestClient, value: str) -> None:
    """Невалидный или слишком длинный X-Request-ID заменяется."""
    response = client.get("/health", headers={"X-Request-ID": value})

    request_id = response.headers["x-request-id"]
    assert request_id != value
    assert _REQUEST_ID_PATTERN.fullmatch(request_id)


def test_access_log_contains_request_details(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Access-log содержит request_id, метод, путь, статус и длительность."""
    caplog.set_level(logging.INFO, logger="dsa_assistant.interfaces.api.middleware")

    client.get("/health?probe=1", headers={"X-Request-ID": "log-check"})

    records = [record for record in caplog.records if getattr(record, "event", None)]
    assert len(records) == 1
    record = records[0]
    assert record.request_id == "log-check"
    assert record.method == "GET"
    assert record.path == "/health"
    assert record.status_code == 200
    assert record.duration_ms >= 0
