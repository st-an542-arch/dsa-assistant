"""Unit-тесты единицы работы на фейковой сессии."""

import pytest

from dsa_assistant.infra.db.uow import (
    SqlAlchemyUnitOfWork,
    SqlAlchemyUnitOfWorkFactory,
)


class FakeSession:
    """Сессия, записывающая вызовы жизненного цикла."""

    def __init__(self) -> None:
        self.committed = 0
        self.rolled_back = 0
        self.closed = 0

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        self.rolled_back += 1

    async def close(self) -> None:
        self.closed += 1


class FakeSessionFactory:
    """Создаёт новые фейковые сессии и запоминает их."""

    def __init__(self) -> None:
        self.sessions: list[FakeSession] = []

    def __call__(self) -> FakeSession:
        session = FakeSession()
        self.sessions.append(session)
        return session


def make_uow() -> tuple[SqlAlchemyUnitOfWork, FakeSessionFactory]:
    """Строит единицу работы с фейковой фабрикой сессий."""
    factory = FakeSessionFactory()
    return SqlAlchemyUnitOfWork(factory), factory


async def test_commit_closes_session_without_rollback() -> None:
    """После commit сессия закрывается, отката нет."""
    uow, factory = make_uow()

    async with uow:
        await uow.commit()

    session = factory.sessions[0]
    assert session.committed == 1
    assert session.rolled_back == 0
    assert session.closed == 1


async def test_exit_without_commit_rolls_back() -> None:
    """Незакоммиченные изменения откатываются при выходе."""
    uow, factory = make_uow()

    async with uow:
        pass

    session = factory.sessions[0]
    assert session.committed == 0
    assert session.rolled_back == 1
    assert session.closed == 1


async def test_exception_inside_context_rolls_back_and_propagates() -> None:
    """Исключение внутри контекста откатывает транзакцию и пробрасывается."""
    uow, factory = make_uow()

    with pytest.raises(RuntimeError, match="boom"):
        async with uow:
            raise RuntimeError("boom")

    session = factory.sessions[0]
    assert session.rolled_back == 1
    assert session.closed == 1


async def test_repeated_commit_is_safe() -> None:
    """Повторный commit не коммитит транзакцию второй раз."""
    uow, factory = make_uow()

    async with uow:
        await uow.commit()
        await uow.commit()

    session = factory.sessions[0]
    assert session.committed == 1
    assert session.rolled_back == 0


async def test_repeated_rollback_is_safe() -> None:
    """Повторный rollback не откатывает транзакцию второй раз."""
    uow, factory = make_uow()

    async with uow:
        await uow.rollback()
        await uow.rollback()

    session = factory.sessions[0]
    assert session.rolled_back == 1


async def test_commit_after_rollback_does_not_commit() -> None:
    """После rollback commit не фиксирует изменения."""
    uow, factory = make_uow()

    async with uow:
        await uow.rollback()
        await uow.commit()

    session = factory.sessions[0]
    assert session.committed == 0
    assert session.rolled_back == 1


async def test_each_uow_gets_new_session() -> None:
    """Каждая единица работы создаёт собственную сессию."""
    factory = FakeSessionFactory()
    uow_factory = SqlAlchemyUnitOfWorkFactory(factory)

    async with uow_factory() as first:
        await first.commit()
    async with uow_factory() as second:
        await second.commit()

    assert len(factory.sessions) == 2
    assert factory.sessions[0] is not factory.sessions[1]
    assert all(session.closed == 1 for session in factory.sessions)


def test_repositories_require_open_uow() -> None:
    """До входа в контекст репозитории недоступны."""
    uow, _ = make_uow()

    with pytest.raises(RuntimeError, match="не открыта"):
        _ = uow.users


async def test_repositories_are_cached_per_uow() -> None:
    """Репозитории создаются один раз на единицу работы."""
    uow, _ = make_uow()

    async with uow:
        assert uow.users is uow.users
        assert uow.chats is uow.chats
        assert uow.messages is uow.messages


async def test_commit_after_exit_raises() -> None:
    """После закрытия единицы работы commit невозможен."""
    uow, _ = make_uow()

    async with uow:
        pass

    with pytest.raises(RuntimeError, match="не открыта"):
        await uow.commit()
