"""Фикстуры тестов HTTP API."""

from collections.abc import Callable, Iterator

import pytest
from application.fakes import (
    FakeAccessTokenService,
    FakeAssistantGateway,
    FakeAssistantQueue,
    FakePasswordHasher,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    seed_user,
)
from fastapi.testclient import TestClient

from dsa_assistant.application.common.health import DatabasePing
from dsa_assistant.application.message.ports import AssistantChunk
from dsa_assistant.interfaces.api.app import create_app
from dsa_assistant.interfaces.api.container import Container
from dsa_assistant.settings import Settings

TEST_SECRET = "test-secret-that-is-long-enough-for-hs256"
TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant_test"


@pytest.fixture
def settings() -> Settings:
    """Настройки, не зависящие от локального .env."""
    return Settings(
        database_url=TEST_DATABASE_URL,
        jwt_secret=TEST_SECRET,
        jwt_algorithm="HS256",
        access_token_ttl_minutes=30,
        api_prefix="/api",
        cors_origins=[],
        assistant_backend="stub",
        assistant_max_concurrent=1,
        assistant_queue_limit=100,
        assistant_queue_timeout_seconds=60,
        assistant_stub_answer="Ответ ассистента",
        assistant_stub_chunk_delay_seconds=0,
    )


@pytest.fixture
def assistant_gateway() -> FakeAssistantGateway:
    """Заглушка ассистента с одним чанком ответа."""
    return FakeAssistantGateway([AssistantChunk(text="Ответ ассистента")])


@pytest.fixture
def assistant_queue() -> FakeAssistantQueue:
    """Очередь, сразу выдающая слот."""
    return FakeAssistantQueue()


@pytest.fixture
def db_ping() -> DatabasePing:
    """Успешная проверка БД без реального подключения."""

    async def ping() -> None:
        return None

    return ping


@pytest.fixture
def container(
    settings: Settings,
    uow_factory: FakeUnitOfWorkFactory,
    password_hasher: FakePasswordHasher,
    token_service: FakeAccessTokenService,
    db_ping: DatabasePing,
    assistant_gateway: FakeAssistantGateway,
    assistant_queue: FakeAssistantQueue,
) -> Container:
    """Контейнер с фейковыми зависимостями."""
    return Container(
        settings=settings,
        uow_factory=uow_factory,
        token_service=token_service,
        password_hasher=password_hasher,
        db_ping=db_ping,
        assistant_gateway=assistant_gateway,
        assistant_queue=assistant_queue,
    )


@pytest.fixture
def client_factory() -> Callable[[Container], TestClient]:
    """Создаёт TestClient для произвольного контейнера."""

    def build(container: Container) -> TestClient:
        return TestClient(create_app(container))

    return build


@pytest.fixture
def client(
    container: Container, client_factory: Callable[[Container], TestClient]
) -> Iterator[TestClient]:
    """Клиент приложения с фейковыми зависимостями."""
    with client_factory(container) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(
    store: InMemoryStore,
    token_service: FakeAccessTokenService,
) -> dict[str, str]:
    """Заголовок авторизации для пользователя по умолчанию."""
    user = seed_user(store)
    assert user.id is not None
    return {"Authorization": f"Bearer {token_service.issue(user.id)}"}
