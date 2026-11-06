"""Тесты каркаса HTTP-приложения."""

from dataclasses import replace

from fastapi.testclient import TestClient

from dsa_assistant.interfaces.api.app import create_app
from dsa_assistant.interfaces.api.container import Container


def test_health_returns_ok(client: TestClient) -> None:
    """Health-эндпоинт доступен без авторизации."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_ok_when_database_available(client: TestClient) -> None:
    """Readiness возвращает 200 при успешной проверке БД."""
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


def test_ready_returns_503_when_database_unavailable(
    client_factory,
    container: Container,
) -> None:
    """Readiness возвращает 503, если проверка БД завершилась ошибкой."""

    async def failing_ping() -> None:
        raise RuntimeError("database is down")

    with client_factory(replace(container, db_ping=failing_ping)) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "error"},
    }


def test_ready_is_available_without_token(client: TestClient) -> None:
    """Readiness не требует авторизации."""
    response = client.get("/ready", headers={})

    assert response.status_code == 200


def test_internal_error_response_contains_request_id(container: Container) -> None:
    """Даже необработанная ошибка возвращает X-Request-ID."""
    app = create_app(container)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"X-Request-ID": "boom-id"})

    assert response.status_code == 500
    assert response.headers["x-request-id"] == "boom-id"


def test_openapi_contains_api_routes(client: TestClient) -> None:
    """OpenAPI-схема содержит эндпоинты API."""
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/auth/register" in paths
    assert "/api/chats/{chat_id}/messages/stream" in paths


def test_docs_are_available(client: TestClient) -> None:
    """Swagger UI доступен."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_cors_headers_for_configured_origin(
    client_factory,
    container: Container,
) -> None:
    """Настроенный origin получает CORS-заголовки."""
    settings = container.settings.model_copy(update={"cors_origins": ["http://localhost:5173"]})
    with_cors = replace(container, settings=settings)

    with client_factory(with_cors) as client:
        response = client.options(
            "/api/chats",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "x-request-id" in response.headers
