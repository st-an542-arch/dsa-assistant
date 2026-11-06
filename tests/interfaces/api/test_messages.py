"""Тесты эндпоинта списка сообщений диалога."""

from datetime import timedelta

import pytest
from application.fakes import BASE_TIME, InMemoryStore, seed_chat, seed_message
from fastapi.testclient import TestClient

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.message.enums import MessageRole


def test_list_messages_returns_chronological_page(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Сообщения возвращаются в хронологическом порядке с metadata."""
    chat = seed_chat(store, UserId(1))
    seed_message(
        store,
        chat.id,
        role=MessageRole.USER,
        content="Первый",
        created_at=BASE_TIME,
    )
    seed_message(
        store,
        chat.id,
        role=MessageRole.ASSISTANT,
        content="Второй",
        metadata={"model": "stub"},
        created_at=BASE_TIME + timedelta(seconds=1),
    )

    response = client.get(f"/api/chats/{chat.id}/messages", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert [message["content"] for message in body] == ["Первый", "Второй"]
    assert [message["role"] for message in body] == ["user", "assistant"]
    assert body[0]["chat_id"] == int(chat.id)
    assert body[1]["metadata"] == {"model": "stub"}


def test_list_messages_applies_limit_and_offset(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """limit и offset ограничивают страницу."""
    chat = seed_chat(store, UserId(1))
    for index in range(5):
        seed_message(
            store,
            chat.id,
            content=f"message-{index}",
            created_at=BASE_TIME + timedelta(seconds=index),
        )

    response = client.get(
        f"/api/chats/{chat.id}/messages?limit=2&offset=1",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert [message["content"] for message in response.json()] == [
        "message-1",
        "message-2",
    ]


def test_list_messages_of_empty_chat(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """У диалога без сообщений возвращается пустой список."""
    chat = seed_chat(store, UserId(1))

    response = client.get(f"/api/chats/{chat.id}/messages", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == []


def test_list_messages_of_foreign_chat_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Чужой диалог неотличим от несуществующего."""
    foreign = seed_chat(store, UserId(2))

    response = client.get(f"/api/chats/{foreign.id}/messages", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=101", "offset=-1"],
)
def test_list_messages_validates_pagination(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    query: str,
) -> None:
    """Некорректные limit и offset отклоняются."""
    chat = seed_chat(store, UserId(1))

    response = client.get(
        f"/api/chats/{chat.id}/messages?{query}",
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_list_messages_requires_authentication(client: TestClient) -> None:
    """Без токена список сообщений недоступен."""
    response = client.get("/api/chats/1/messages")

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"
