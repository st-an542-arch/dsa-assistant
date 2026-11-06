"""Единица работы на SQLAlchemy: одна сессия и репозитории на транзакцию."""

from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession

from dsa_assistant.infra.db.repositories import (
    SqlAlchemyChatRepository,
    SqlAlchemyMessageRepository,
    SqlAlchemyUserRepository,
)


class SqlAlchemyUnitOfWork:
    """Транзакция, объединяющая репозитории в одну сессию.

    Сессия создаётся при входе в контекст и закрывается при выходе.
    Незакоммиченные изменения откатываются.
    """

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None
        self._users: SqlAlchemyUserRepository | None = None
        self._chats: SqlAlchemyChatRepository | None = None
        self._messages: SqlAlchemyMessageRepository | None = None
        self._committed = False
        self._rolled_back = False

    def _require_session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("Единица работы ещё не открыта")
        return self._session

    @property
    def users(self) -> SqlAlchemyUserRepository:
        """Репозиторий пользователей текущей транзакции."""
        if self._users is None:
            self._users = SqlAlchemyUserRepository(self._require_session())
        return self._users

    @property
    def chats(self) -> SqlAlchemyChatRepository:
        """Репозиторий диалогов текущей транзакции."""
        if self._chats is None:
            self._chats = SqlAlchemyChatRepository(self._require_session())
        return self._chats

    @property
    def messages(self) -> SqlAlchemyMessageRepository:
        """Репозиторий сообщений текущей транзакции."""
        if self._messages is None:
            self._messages = SqlAlchemyMessageRepository(self._require_session())
        return self._messages

    async def __aenter__(self) -> Self:
        """Открывает новую сессию и возвращает единицу работы."""
        if self._session is not None:
            raise RuntimeError("Единица работы уже открыта")
        self._session = self._session_factory()
        self._committed = False
        self._rolled_back = False
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None:
        """Откатывает незакоммиченные изменения и закрывает сессию."""
        session = self._session
        if session is None:
            return None
        try:
            if not self._committed and not self._rolled_back:
                await session.rollback()
                self._rolled_back = True
        finally:
            self._users = None
            self._chats = None
            self._messages = None
            self._session = None
            await session.close()
        return None

    async def commit(self) -> None:
        """Фиксирует изменения текущей транзакции; повторный вызов безопасен."""
        session = self._require_session()
        if self._committed or self._rolled_back:
            return
        await session.commit()
        self._committed = True

    async def rollback(self) -> None:
        """Откатывает изменения текущей транзакции; повторный вызов безопасен."""
        session = self._session
        if session is None or self._rolled_back:
            return
        await session.rollback()
        self._rolled_back = True


class SqlAlchemyUnitOfWorkFactory:
    """Создаёт новую единицу работы на каждую транзакцию."""

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory

    def __call__(self) -> SqlAlchemyUnitOfWork:
        """Возвращает новую единицу работы."""
        return SqlAlchemyUnitOfWork(self._session_factory)
