"""Integration-тесты единицы работы с реальным PostgreSQL."""

import os

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login, PasswordHash, UserName
from dsa_assistant.infra.db.base import Base
from dsa_assistant.infra.db.uow import SqlAlchemyUnitOfWorkFactory
from dsa_assistant.settings import get_settings

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="TEST_DATABASE_URL не задан",
    ),
]


def make_user(login: str) -> User:
    """Строит тестового пользователя."""
    return User.create(
        login=Login(login),
        user_name=UserName("Тест"),
        password_hash=PasswordHash("hashed-password"),
    )


async def test_uow_commit_and_rollback_with_postgres() -> None:
    """Commit сохраняет данные, а выход без commit откатывает их."""
    assert TEST_DATABASE_URL is not None
    if TEST_DATABASE_URL == get_settings().database_url:
        pytest.skip("TEST_DATABASE_URL совпадает с рабочей базой")

    engine = create_async_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    factory = SqlAlchemyUnitOfWorkFactory(async_sessionmaker(engine, expire_on_commit=False))

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    try:
        async with factory() as uow:
            created = await uow.users.add(make_user("integration_commit"))
            assert created.id is not None
            await uow.commit()
        user_id = UserId(created.id)

        async with factory() as uow:
            stored = await uow.users.get(user_id)
            assert stored is not None
            assert stored.login == Login("integration_commit")

        async with factory() as uow:
            await uow.users.add(make_user("integration_rollback"))

        async with factory() as uow:
            assert await uow.users.exists_by_login(Login("integration_rollback")) is False
    finally:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()
