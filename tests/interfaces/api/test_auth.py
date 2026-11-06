"""Тесты эндпоинтов регистрации и входа."""

from dataclasses import replace

from application.fakes import FakeUnitOfWorkFactory, InMemoryStore, seed_user
from fastapi.testclient import TestClient

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.infra.security.passwords import get_password_hasher
from dsa_assistant.interfaces.api.container import Container

REGISTER_BODY = {
    "login": "ivan",
    "user_name": "Иван",
    "password": "password1",
}


def test_register_returns_201_and_token(
    client: TestClient,
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Регистрация создаёт пользователя и возвращает access-токен."""
    response = client.post("/api/auth/register", json=REGISTER_BODY)

    assert response.status_code == 201
    body = response.json()
    assert body["access_token"] == "token-1"
    assert body["token_type"] == "bearer"
    assert body["user"]["id"] == 1
    assert body["user"]["login"] == "ivan"
    assert body["user"]["user_name"] == "Иван"
    assert "created_at" in body["user"]
    assert "password" not in response.text

    stored = store.users[UserId(1)]
    assert stored.password_hash.value == "hashed:password1"
    assert uow_factory.commit_count == 1


def test_login_returns_200_and_token(
    client: TestClient,
    store: InMemoryStore,
) -> None:
    """Верные учётные данные дают профиль и токен."""
    user = seed_user(store, login="ivan", password="password1")

    response = client.post(
        "/api/auth/login",
        json={"login": "ivan", "password": "password1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] == f"token-{user.id}"
    assert body["user"]["id"] == int(user.id)


def test_login_with_wrong_password_returns_401(client: TestClient, store: InMemoryStore) -> None:
    """Неверный пароль даёт 401 с WWW-Authenticate."""
    seed_user(store, login="ivan", password="password1")

    response = client.post(
        "/api/auth/login",
        json={"login": "ivan", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["code"] == "authentication_failed"


def test_register_duplicate_login_returns_409(
    client: TestClient,
    store: InMemoryStore,
) -> None:
    """Занятый логин даёт 409."""
    seed_user(store, login="ivan")

    response = client.post("/api/auth/register", json=REGISTER_BODY)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_register_validation_returns_422_without_input(
    client: TestClient,
) -> None:
    """Невалидные поля дают 422, а детали не раскрывают пароль."""
    response = client.post(
        "/api/auth/register",
        json={"login": "ab", "user_name": "", "password": "short"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["details"]
    assert all("input" not in detail for detail in body["details"])


def test_login_validation_returns_422(client: TestClient) -> None:
    """Слишком короткие логин и пароль отклоняются транспортом."""
    response = client.post(
        "/api/auth/login",
        json={"login": "ab", "password": "short"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_me_requires_token(client: TestClient) -> None:
    """Без заголовка Authorization эндпоинт возвращает 401."""
    response = client.get("/api/users/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["code"] == "invalid_token"


def test_me_rejects_malformed_token(client: TestClient) -> None:
    """Неизвестный токен даёт 401."""
    response = client.get(
        "/api/users/me",
        headers={"Authorization": "Bearer unknown-token"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_token"


def test_register_returns_503_without_password_hasher(
    client_factory,
    container: Container,
) -> None:
    """Заглушка хэшера превращает регистрацию в 503."""
    unavailable = replace(container, password_hasher=get_password_hasher())

    with client_factory(unavailable) as client:
        response = client.post("/api/auth/register", json=REGISTER_BODY)

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"


def test_login_returns_503_without_password_hasher(
    client_factory,
    container: Container,
    store: InMemoryStore,
) -> None:
    """Без настроенного хэшера вход возвращает 503."""
    seed_user(store, login="ivan", password="password1")
    unavailable = replace(container, password_hasher=get_password_hasher())

    with client_factory(unavailable) as client:
        response = client.post(
            "/api/auth/login",
            json={"login": "ivan", "password": "password1"},
        )

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
