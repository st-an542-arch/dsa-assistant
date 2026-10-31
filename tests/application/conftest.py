"""Общие фикстуры unit-тестов слоя приложения."""

import pytest

from application.fakes import (
    FakeAccessTokenService,
    FakePasswordHasher,
    FakeUnitOfWorkFactory,
    InMemoryStore,
)


@pytest.fixture
def store() -> InMemoryStore:
    """Чистое in-memory хранилище."""
    return InMemoryStore()


@pytest.fixture
def uow_factory(store: InMemoryStore) -> FakeUnitOfWorkFactory:
    """Фабрика единиц работы над общим хранилищем."""
    return FakeUnitOfWorkFactory(store)


@pytest.fixture
def password_hasher() -> FakePasswordHasher:
    """Детерминированный хэшер паролей."""
    return FakePasswordHasher()


@pytest.fixture
def token_service() -> FakeAccessTokenService:
    """Сервис предсказуемых access-токенов."""
    return FakeAccessTokenService()
