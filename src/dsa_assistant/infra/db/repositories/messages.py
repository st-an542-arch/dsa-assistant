"""Репозиторий сообщений на SQLAlchemy."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dsa_assistant.domain.common.ids import ChatId
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.repositories import MessageRepository
from dsa_assistant.infra.db import mappers
from dsa_assistant.infra.db import models as orm


class SqlAlchemyMessageRepository(MessageRepository):
    """Хранилище сообщений в PostgreSQL.

    Методы только сбрасывают изменения в БД (flush);
    коммит и откат выполняет вызывающий код.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, message: Message) -> Message:
        """Сохраняет новое сообщение и возвращает его с назначенным id."""
        row = mappers.message_to_orm(message)
        self._session.add(row)
        await self._session.flush()
        return mappers.message_to_domain(row)

    async def list_by_chat(
        self,
        chat_id: ChatId,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Message]:
        """Возвращает сообщения диалога в хронологическом порядке."""
        statement = (
            select(orm.Message)
            .where(orm.Message.chat_id == chat_id)
            .order_by(orm.Message.created_at.asc(), orm.Message.message_id.asc())
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        rows = await self._session.scalars(statement)
        return [mappers.message_to_domain(row) for row in rows]
