"""Тесты потокового ответа ассистента через SSE."""

import json
from dataclasses import replace
from typing import Any

import pytest
from application.fakes import (
    FakeAssistantGateway,
    FakeAssistantQueue,
    InMemoryStore,
    queue_updates,
    seed_chat,
)
from fastapi.testclient import TestClient

from dsa_assistant.application.common.errors import QueueFullError, QueueTimeoutError
from dsa_assistant.application.message.ports import AssistantChunk, QueueUpdate
from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.interfaces.api.container import Container


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Разбирает поток SSE на пары (event, data)."""
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event = ""
        data: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        events.append((event, data))
    return events


def post_message(
    client: TestClient,
    chat_id: int,
    headers: dict[str, str],
    content: str = "Вопрос",
):
    """Отправляет сообщение в потоковый эндпоинт."""
    return client.post(
        f"/api/chats/{chat_id}/messages/stream",
        headers=headers,
        json={"content": content},
    )


def test_stream_happy_path_saves_messages(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Успешный поток завершается completed и сохраняет пару сообщений."""
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"

    events = parse_sse(response.text)
    assert [name for name, _ in events] == [
        "generation_started",
        "delta",
        "completed",
    ]
    assert events[0][1] == {}
    assert events[1][1] == {"text": "Ответ ассистента"}

    completed = events[2][1]
    assert completed["user_message"]["content"] == "Вопрос"
    assert completed["user_message"]["role"] == "user"
    assert completed["assistant_message"]["content"] == "Ответ ассистента"
    assert completed["assistant_message"]["role"] == "assistant"
    assert completed["user_message"]["id"] in store.messages
    assert completed["assistant_message"]["id"] in store.messages
    assert len(store.messages) == 2
    assert assistant_queue.leases[0].released


def test_stream_reports_queue_positions(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """События queued и queue_position передают позицию в очереди."""
    chat = seed_chat(store, UserId(1))
    assistant_queue._updates = queue_updates(2, 1)

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == [
        "queued",
        "queue_position",
        "generation_started",
        "delta",
        "completed",
    ]
    assert events[0][1] == {"position": 2}
    assert events[1][1] == {"position": 1}


def test_stream_queue_full_fails_without_saving(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Переполненная очередь даёт терминальное failed и не пишет сообщения."""
    chat = seed_chat(store, UserId(1))
    assistant_queue._enqueue_error = QueueFullError("Очередь переполнена")

    response = post_message(client, chat.id, auth_headers)

    assert response.status_code == 200
    events = parse_sse(response.text)
    assert events == [("failed", {"code": "queue_full", "message": "Очередь переполнена"})]
    assert store.messages == {}
    assert assistant_queue.leases == []


def test_stream_queue_timeout_fails_without_saving(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Таймаут очереди даёт queued и failed, сообщения не сохраняются."""
    chat = seed_chat(store, UserId(1))
    assistant_queue._updates = [QueueUpdate(position=1, acquired=False)]
    assistant_queue._updates_error = QueueTimeoutError("Истекло время ожидания")

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["queued", "failed"]
    assert events[1][1] == {
        "code": "queue_timeout",
        "message": "Истекло время ожидания",
    }
    assert store.messages == {}
    assert assistant_queue.leases[0].released


def test_stream_llm_error_fails_without_saving(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway: FakeAssistantGateway,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Ошибка провайдера после дельт даёт failed без записи."""
    chat = seed_chat(store, UserId(1))
    assistant_gateway.error = RuntimeError("Провайдер недоступен")

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == [
        "generation_started",
        "delta",
        "failed",
    ]
    assert events[1][1] == {"text": "Ответ ассистента"}
    assert events[2][1]["code"] == "assistant_unavailable"
    assert store.messages == {}
    assert assistant_queue.leases[0].released


def test_stream_empty_answer_fails_without_saving(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway: FakeAssistantGateway,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Пустой ответ ассистента даёт failed и не сохраняется."""
    chat = seed_chat(store, UserId(1))
    assistant_gateway.chunks = []

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["generation_started", "failed"]
    assert events[1][1]["code"] == "assistant_unavailable"
    assert store.messages == {}
    assert assistant_queue.leases[0].released


def test_stream_foreign_chat_returns_404_before_stream(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Чужой диалог даёт обычный JSON 404 до открытия потока."""
    foreign = seed_chat(store, UserId(2))

    response = post_message(client, foreign.id, auth_headers)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == "not_found"
    assert assistant_queue.leases == []


@pytest.mark.parametrize("content", ["", "   ", "x" * 8001])
def test_stream_invalid_content_returns_422_before_stream(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_queue: FakeAssistantQueue,
    content: str,
) -> None:
    """Невалидный текст даёт обычный JSON 422 до открытия потока."""
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers, content=content)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert assistant_queue.leases == []


def test_stream_404_takes_precedence_over_invalid_content(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Для чужого диалога сначала возвращается 404, а не 422."""
    foreign = seed_chat(store, UserId(2))

    response = post_message(client, foreign.id, auth_headers, content="   ")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_stream_returns_503_without_assistant(
    client_factory,
    container: Container,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Без настроенного ассистента потоковый эндпоинт возвращает 503."""
    chat = seed_chat(store, UserId(1))
    unavailable = replace(container, assistant_gateway=None, assistant_queue=None)

    with client_factory(unavailable) as client:
        response = post_message(client, chat.id, auth_headers)

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"


def test_stream_invalid_content_takes_precedence_over_503(
    client_factory,
    container: Container,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Невалидный текст проверяется раньше доступности ассистента."""
    chat = seed_chat(store, UserId(1))
    unavailable = replace(container, assistant_gateway=None, assistant_queue=None)

    with client_factory(unavailable) as client:
        response = post_message(client, chat.id, auth_headers, content="   ")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_stream_foreign_chat_takes_precedence_over_503(
    client_factory,
    container: Container,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Чужой диалог проверяется раньше доступности ассистента."""
    foreign = seed_chat(store, UserId(2))
    unavailable = replace(container, assistant_gateway=None, assistant_queue=None)

    with client_factory(unavailable) as client:
        response = post_message(client, foreign.id, auth_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_stream_requires_authentication(client: TestClient) -> None:
    """Без токена потоковый эндпоинт возвращает 401."""
    response = client.post("/api/chats/1/messages/stream", json={"content": "Вопрос"})

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"


def test_stream_multiple_deltas_keep_order_and_unicode(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway,
) -> None:
    """Несколько delta приходят по порядку, Unicode и пустые чанки не ломают поток."""
    assistant_gateway.chunks = [
        AssistantChunk(text="При"),
        AssistantChunk(text="вет"),
        AssistantChunk(text=" 👋"),
        AssistantChunk(text=""),
    ]
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers, content="Привет")

    events = parse_sse(response.text)
    names = [name for name, _ in events]
    deltas = [data["text"] for name, data in events if name == "delta"]

    assert names == ["generation_started", "delta", "delta", "delta", "completed"]
    assert deltas == ["При", "вет", " 👋"]
    assert events[-1][1]["assistant_message"]["content"] == "Привет 👋"
    assert len(store.messages) == 2


def test_stream_raw_sse_frame_format(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway,
) -> None:
    """Кадры SSE имеют формат event/data с компактным JSON и пустой строкой."""
    assistant_gateway.chunks = [AssistantChunk(text="ok")]
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers)

    assert response.text.startswith("event: generation_started\ndata: {}\n\n")
    assert 'event: delta\ndata: {"text":"ok"}\n\n' in response.text
    assert response.text.endswith("\n\n")


def test_stream_assistant_error_after_delta_emits_failed(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway,
    assistant_queue: FakeAssistantQueue,
) -> None:
    """Ошибка ассистента после delta завершает поток failed и не сохраняет сообщения."""
    assistant_gateway.chunks = [AssistantChunk(text="часть")]
    assistant_gateway.error = RuntimeError("ошибка модели")
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["generation_started", "delta", "failed"]
    assert events[1][1] == {"text": "часть"}
    assert events[2][1]["code"] == "assistant_unavailable"
    assert store.messages == {}
    assert assistant_queue.leases[0].released


def test_stream_empty_answer_fails_without_delta(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    assistant_gateway,
) -> None:
    """Пустой ответ ассистента даёт failed без delta и без сохранения."""
    assistant_gateway.chunks = [AssistantChunk(text="")]
    chat = seed_chat(store, UserId(1))

    response = post_message(client, chat.id, auth_headers)

    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["generation_started", "failed"]
    assert events[1][1]["code"] == "assistant_unavailable"
    assert store.messages == {}
