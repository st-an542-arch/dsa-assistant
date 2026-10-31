"""Репозиторий диалогов на SQLAlchemy."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.repositories import ChatRepository
from dsa_assistant.domain.common.errors import NotFoundError
from dsa_assistant.domain.common.ids import ChatId, UserId
from dsa_assistant.infra.db import mappers
from dsa_assistant.infra.db import models as orm


class SqlAlchemyChatRepository(ChatRepository):
    """Хранилище диалогов в PostgreSQL.

    Методы только сбрасывают изменения в БД (flush);
    коммит и откат выполняет вызывающий код.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, chat: Chat) -> Chat:
        """Сохраняет новый диалог и возвращает его с назначенным id."""
        row = mappers.chat_to_orm(chat)
        self._session.add(row)
        await self._session.flush()
        return mappers.chat_to_domain(row)

    async def get(self, chat_id: ChatId) -> Chat | None:
        """Возвращает диалог по id или None, если его нет."""
        row = await self._session.get(orm.Chat, chat_id)
        if row is None:
            return None
        return mappers.chat_to_domain(row)

    async def list_by_user(self, user_id: UserId) -> list[Chat]:
        """Возвращает диалоги пользователя, начиная с последних изменённых."""
        rows = await self._session.scalars(
            select(orm.Chat)
            .where(orm.Chat.user_id == user_id)
            .order_by(orm.Chat.updated_at.desc(), orm.Chat.chat_id.desc())
        )
        return [mappers.chat_to_domain(row) for row in rows]

    async def save(self, chat: Chat) -> None:
        """Сохраняет изменения существующего диалога."""
        if chat.id is None:
            raise ValueError("Нельзя сохранить диалог без id")
        row = await self._session.get(orm.Chat, chat.id)
        if row is None:
            raise NotFoundError(f"Диалог с id={chat.id} не найден")
        row.title = chat.title.value
        row.updated_at = chat.updated_at
        await self._session.flush()

    async def delete(self, chat_id: ChatId) -> None:
        """Удаляет диалог вместе со всеми сообщениями."""
        row = await self._session.get(orm.Chat, chat_id)
        if row is None:
            return
        await self._session.delete(row)
        await self._session.flush()
