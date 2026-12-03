"""Тесты эндпоинтов диалогов."""

from datetime import timedelta

import pytest
from application.fakes import BASE_TIME, InMemoryStore, seed_chat, seed_message
from fastapi.testclient import TestClient

from dsa_assistant.domain.common.ids import ChatId, UserId


def test_list_chats_returns_empty_list(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """У нового пользователя нет диалогов."""
    response = client.get("/api/chats", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == []


def test_list_chats_orders_by_updated_at(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Диалоги возвращаются от последних изменённых."""
    older = seed_chat(
        store,
        UserId(1),
        title="Старый",
        created_at=BASE_TIME,
    )
    newer = seed_chat(
        store,
        UserId(1),
        title="Новый",
        created_at=BASE_TIME + timedelta(minutes=1),
    )

    response = client.get("/api/chats", headers=auth_headers)

    assert response.status_code == 200
    assert [chat["id"] for chat in response.json()] == [int(newer.id), int(older.id)]


def test_create_chat_with_default_title(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Без title создаётся диалог с названием по умолчанию."""
    response = client.post("/api/chats", headers=auth_headers, json={})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["title"] == "Новый диалог"
    assert "created_at" in body
    assert "updated_at" in body


def test_create_chat_with_title(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Переданное название сохраняется."""
    response = client.post(
        "/api/chats",
        headers=auth_headers,
        json={"title": "  Алгоритмы  "},
    )

    assert response.status_code == 201
    assert response.json()["title"] == "Алгоритмы"


def test_get_chat_returns_chat(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Владелец получает свой диалог."""
    chat = seed_chat(store, UserId(1), title="Алгоритмы")

    response = client.get(f"/api/chats/{chat.id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["id"] == int(chat.id)
    assert response.json()["title"] == "Алгоритмы"


def test_get_missing_chat_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Несуществующий диалог даёт 404."""
    response = client.get("/api/chats/999", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_foreign_chat_is_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Чужой диалог неотличим от несуществующего."""
    foreign = seed_chat(store, UserId(2), title="Чужой")

    response = client.get(f"/api/chats/{foreign.id}", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_rename_chat(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """PATCH меняет название диалога."""
    chat = seed_chat(store, UserId(1), title="Старое")

    response = client.patch(
        f"/api/chats/{chat.id}",
        headers=auth_headers,
        json={"title": "Новое"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Новое"
    assert store.chats[chat.id].title.value == "Новое"


@pytest.mark.parametrize("title", ["", "   "])
def test_rename_chat_with_invalid_title_returns_422(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
    title: str,
) -> None:
    """Пустое название отклоняется транспортом или доменом."""
    chat = seed_chat(store, UserId(1))

    response = client.patch(
        f"/api/chats/{chat.id}",
        headers=auth_headers,
        json={"title": title},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_delete_chat_returns_204(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Удаление сразу скрывает диалог, сохраняя его для восстановления."""
    chat = seed_chat(store, UserId(1))
    seed_message(store, ChatId(chat.id))

    response = client.delete(f"/api/chats/{chat.id}", headers=auth_headers)

    assert response.status_code == 204
    assert response.content == b""
    assert chat.id not in store.chats
    assert store.messages == {}
    assert ChatId(chat.id) in store.deleted[UserId(1)]


def test_restore_last_deleted_chat_with_messages(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Восстановление возвращает диалог вместе с сообщениями."""
    chat = seed_chat(store, UserId(1), title="Восстановить")
    seed_message(store, ChatId(chat.id), content="Вопрос")
    assert client.delete(f"/api/chats/{chat.id}", headers=auth_headers).status_code == 204

    response = client.post(f"/api/chats/{chat.id}/restore", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["id"] == chat.id
    assert response.json()["title"] == "Восстановить"
    assert chat.id in store.chats
    assert len(store.messages) == 1


def test_restore_missing_chat_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Если удалённых диалогов нет, восстановление отвечает 404."""
    response = client.post("/api/chats/999/restore", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_delete_foreign_chat_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Чужой диалог нельзя удалить."""
    foreign = seed_chat(store, UserId(2))

    response = client.delete(f"/api/chats/{foreign.id}", headers=auth_headers)

    assert response.status_code == 404
    assert foreign.id in store.chats


def test_chats_require_authentication(client: TestClient) -> None:
    """Без токена эндпоинты диалогов возвращают 401."""
    assert client.get("/api/chats").status_code == 401
    assert client.post("/api/chats", json={}).status_code == 401
    assert client.get("/api/chats/1").status_code == 401
    assert client.patch("/api/chats/1", json={"title": "x"}).status_code == 401
    assert client.delete("/api/chats/1").status_code == 401
    assert client.post("/api/chats/1/restore").status_code == 401
    assert client.get("/api/chats/trash").status_code == 401


def test_trash_lists_all_deleted_chats(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Корзина возвращает все удалённые диалоги пользователя."""
    first = seed_chat(store, UserId(1), title="Первый")
    second = seed_chat(store, UserId(1), title="Второй")
    for chat in (first, second):
        assert client.delete(f"/api/chats/{chat.id}", headers=auth_headers).status_code == 204

    response = client.get("/api/chats/trash", headers=auth_headers)

    assert response.status_code == 200
    titles = {item["title"] for item in response.json()}
    assert titles == {"Первый", "Второй"}
