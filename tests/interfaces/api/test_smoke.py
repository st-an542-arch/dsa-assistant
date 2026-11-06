"""E2E smoke: API + stub-ассистент + in-process очередь."""

import json
from typing import Any

from application.fakes import (
    FakeAccessTokenService,
    FakePasswordHasher,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    seed_chat,
    seed_user,
)

from dsa_assistant.application.common.health import DatabasePing
from dsa_assistant.infra.assistant.factory import build_assistant
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue
from dsa_assistant.infra.assistant.stub import StubAssistantGateway
from dsa_assistant.interfaces.api.container import Container
from dsa_assistant.settings import Settings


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


def test_build_assistant_returns_stub_and_queue(settings: Settings) -> None:
    """Для backend=stub фабрика возвращает заглушку и очередь."""
    assistant = build_assistant(settings)

    assert assistant is not None
    gateway, queue = assistant
    assert isinstance(gateway, StubAssistantGateway)
    assert isinstance(queue, AsyncioAssistantQueue)


def test_build_assistant_returns_none_for_disabled_backend(settings: Settings) -> None:
    """Для неизвестного backend ассистент отключён."""
    disabled = settings.model_copy(update={"assistant_backend": "none"})

    assert build_assistant(disabled) is None


def test_smoke_stream_with_real_stub_and_queue(
    client_factory,
    settings: Settings,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
    db_ping: DatabasePing,
    store: InMemoryStore,
) -> None:
    """Полный сценарий: API + stub + очередь + SSE + сохранение в БД."""
    assistant = build_assistant(settings)
    assert assistant is not None
    gateway, queue = assistant
    container = Container(
        settings=settings,
        uow_factory=uow_factory,
        token_service=token_service,
        password_hasher=password_hasher,
        db_ping=db_ping,
        assistant_gateway=gateway,
        assistant_queue=queue,
    )
    user = seed_user(store, login="smoke", password="password1")
    chat = seed_chat(store, user.id)
    headers = {"Authorization": f"Bearer {token_service.issue(user.id)}"}

    with client_factory(container) as client:
        response = client.post(
            f"/api/chats/{chat.id}/messages/stream",
            headers=headers,
            json={"content": "Как решить задачу?"},
        )

    assert response.status_code == 200
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[0] == "generation_started"
    assert "delta" in names
    assert names[-1] == "completed"

    completed = events[-1][1]
    assert completed["user_message"]["content"] == "Как решить задачу?"
    assert completed["assistant_message"]["content"] == settings.assistant_stub_answer
    assert completed["assistant_message"]["metadata"] == {
        "model": "stub",
        "finish_reason": "stop",
    }
    assert len(store.messages) == 2
