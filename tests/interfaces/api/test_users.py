"""Тесты эндпоинтов профиля пользователя."""

import asyncio
from dataclasses import replace

from application.fakes import InMemoryStore, seed_user
from fastapi.testclient import TestClient

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.infra.security.passwords import get_password_hasher
from dsa_assistant.interfaces.api.container import Container


def test_get_me_returns_profile(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Профиль текущего пользователя возвращается по токену."""
    response = client.get("/api/users/me", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 1
    assert body["login"] == "ivan"
    assert body["user_name"] == "Иван"
    assert "created_at" in body
    assert "password" not in response.text


def test_update_me_renames_user(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """PATCH обновляет отображаемое имя."""
    response = client.patch(
        "/api/users/me",
        headers=auth_headers,
        json={"user_name": "  Пётр  "},
    )

    assert response.status_code == 200
    assert response.json()["user_name"] == "Пётр"
    assert store.users[UserId(1)].user_name.value == "Пётр"


def test_update_me_validation_returns_422(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Пустое имя отклоняется Pydantic."""
    response = client.patch(
        "/api/users/me",
        headers=auth_headers,
        json={"user_name": ""},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_change_password_returns_204(
    client: TestClient,
    auth_headers: dict[str, str],
    store: InMemoryStore,
) -> None:
    """Смена пароля сохраняет новый хэш и возвращает пустой ответ."""
    response = client.post(
        "/api/users/me/password",
        headers=auth_headers,
        json={"current_password": "password1", "new_password": "new-password"},
    )

    assert response.status_code == 204
    assert response.content == b""
    assert store.users[UserId(1)].password_hash.value == "hashed:new-password"


def test_change_password_rejects_wrong_current_password(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Неверный текущий пароль даёт 401."""
    response = client.post(
        "/api/users/me/password",
        headers=auth_headers,
        json={"current_password": "wrong-password", "new_password": "new-password"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "authentication_failed"


def test_change_password_validation_returns_422(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    """Слишком короткий новый пароль отклоняется транспортом."""
    response = client.post(
        "/api/users/me/password",
        headers=auth_headers,
        json={"current_password": "password1", "new_password": "short"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_change_password_rehashes_with_argon2id(
    client_factory,
    container: Container,
    store: InMemoryStore,
    token_service,
) -> None:
    """Смена пароля сохраняет новый Argon2id-хэш и отменяет старый пароль."""
    hashed = asyncio.run(get_password_hasher().hash("password1"))
    user = seed_user(store, login="ivan", password_hash=hashed.value)
    assert user.id is not None
    headers = {"Authorization": f"Bearer {token_service.issue(user.id)}"}
    real_hasher = replace(container, password_hasher=get_password_hasher())

    with client_factory(real_hasher) as client:
        response = client.post(
            "/api/users/me/password",
            headers=headers,
            json={"current_password": "password1", "new_password": "new-password"},
        )
        old_password_again = client.post(
            "/api/users/me/password",
            headers=headers,
            json={"current_password": "password1", "new_password": "another-password"},
        )

    assert response.status_code == 204
    assert old_password_again.status_code == 401

    new_hash = store.users[user.id].password_hash.value
    assert new_hash.startswith("$argon2id$")
    assert new_hash != hashed.value


def test_me_rejects_token_of_unknown_user(
    client: TestClient,
    token_service,
) -> None:
    """Токен несуществующего пользователя даёт 404."""
    token = token_service.issue(UserId(999))

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
