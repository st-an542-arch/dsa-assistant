"""Порты единицы работы и её фабрики."""

from types import TracebackType
from typing import Protocol, Self

from dsa_assistant.domain.chat.repositories import ChatRepository
from dsa_assistant.domain.message.repositories import MessageRepository
from dsa_assistant.domain.user.repositories import UserRepository


class UnitOfWork(Protocol):
    """Транзакция, объединяющая репозитории в одну сессию."""

    @property
    def users(self) -> UserRepository:
        """Репозиторий пользователей текущей транзакции."""
        ...

    @property
    def chats(self) -> ChatRepository:
        """Репозиторий диалогов текущей транзакции."""
        ...

    @property
    def messages(self) -> MessageRepository:
        """Репозиторий сообщений текущей транзакции."""
        ...

    async def __aenter__(self) -> Self:
        """Открывает транзакцию и возвращает единицу работы."""
        ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None:
        """Закрывает транзакцию, откатывая незафиксированные изменения."""
        ...

    async def commit(self) -> None:
        """Фиксирует изменения текущей транзакции."""
        ...

    async def rollback(self) -> None:
        """Откатывает изменения текущей транзакции."""
        ...


class UnitOfWorkFactory(Protocol):
    """Создаёт новую единицу работы на каждую транзакцию."""

    def __call__(self) -> UnitOfWork:
        """Возвращает новую единицу работы."""
        ...
