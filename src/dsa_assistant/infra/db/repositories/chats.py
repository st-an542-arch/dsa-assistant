"""Репозиторий диалогов на SQLAlchemy."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from dsa_assistant.domain.chat.entities import Chat, DeletedChat
from dsa_assistant.domain.chat.repositories import ChatRepository
from dsa_assistant.domain.common.errors import NotFoundError
from dsa_assistant.domain.common.ids import ChatId, UserId
from dsa_assistant.domain.common.time import utc_now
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
        if row is None or row.deleted_at is not None:
            return None
        return mappers.chat_to_domain(row)

    async def list_by_user(self, user_id: UserId) -> list[Chat]:
        """Возвращает диалоги пользователя, начиная с последних изменённых."""
        rows = await self._session.scalars(
            select(orm.Chat)
            .where(orm.Chat.user_id == user_id, orm.Chat.deleted_at.is_(None))
            .order_by(orm.Chat.updated_at.desc(), orm.Chat.chat_id.desc())
        )
        return [mappers.chat_to_domain(row) for row in rows]

    async def save(self, chat: Chat) -> None:
        """Сохраняет изменения существующего диалога."""
        if chat.id is None:
            raise ValueError("Нельзя сохранить диалог без id")
        row = await self._session.get(orm.Chat, chat.id)
        if row is None or row.deleted_at is not None:
            raise NotFoundError(f"Диалог с id={chat.id} не найден")
        row.title = chat.title.value
        row.updated_at = chat.updated_at
        await self._session.flush()

    async def delete(self, chat_id: ChatId, *, now: datetime) -> None:
        """Переносит диалог в корзину, сохраняя его сообщения."""
        row = await self._session.get(orm.Chat, chat_id)
        if row is None or row.deleted_at is not None:
            return
        row.deleted_at = now
        await self._session.flush()

    async def list_deleted(self, user_id: UserId) -> list[DeletedChat]:
        rows = await self._session.scalars(
            select(orm.Chat)
            .where(orm.Chat.user_id == user_id, orm.Chat.deleted_at.is_not(None))
            .order_by(orm.Chat.deleted_at.desc(), orm.Chat.chat_id.desc())
        )
        return [
            DeletedChat(chat=mappers.chat_to_domain(row), deleted_at=row.deleted_at)
            for row in rows
            if row.deleted_at is not None
        ]

    async def restore(self, chat_id: ChatId, user_id: UserId) -> Chat | None:
        row = await self._session.get(orm.Chat, chat_id)
        if row is None or row.user_id != user_id or row.deleted_at is None:
            return None
        row.deleted_at = None
        row.updated_at = utc_now()
        await self._session.flush()
        return mappers.chat_to_domain(row)

    async def purge_deleted(self, before: datetime) -> int:
        ids = list(
            await self._session.scalars(
                select(orm.Chat.chat_id).where(
                    orm.Chat.deleted_at.is_not(None),
                    orm.Chat.deleted_at < before,
                )
            )
        )
        if not ids:
            return 0
        await self._session.execute(
            delete(orm.Chat).where(
                orm.Chat.chat_id.in_(ids),
                orm.Chat.deleted_at.is_not(None),
            )
        )
        await self._session.flush()
        return len(ids)
