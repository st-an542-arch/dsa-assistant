"""Репозиторий пользователей на SQLAlchemy."""

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from dsa_assistant.domain.common.errors import ConflictError, NotFoundError
from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.repositories import UserRepository
from dsa_assistant.domain.user.value_objects import Login
from dsa_assistant.infra.db import mappers
from dsa_assistant.infra.db import models as orm


class SqlAlchemyUserRepository(UserRepository):
    """Хранилище пользователей в PostgreSQL.

    Методы только сбрасывают изменения в БД (flush);
    коммит и откат выполняет вызывающий код.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, user: User) -> User:
        """Сохраняет нового пользователя и возвращает его с назначенным id."""
        row = mappers.user_to_orm(user)
        self._session.add(row)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError("Пользователь с таким логином уже существует") from exc
        return mappers.user_to_domain(row)

    async def get(self, user_id: UserId) -> User | None:
        """Возвращает пользователя по id или None, если его нет."""
        row = await self._session.get(orm.User, user_id)
        if row is None:
            return None
        return mappers.user_to_domain(row)

    async def get_by_login(self, login: Login) -> User | None:
        """Возвращает пользователя по логину или None, если его нет."""
        rows = await self._session.scalars(
            select(orm.User).where(orm.User.login == login.value)
        )
        row = rows.one_or_none()
        if row is None:
            return None
        return mappers.user_to_domain(row)

    async def exists_by_login(self, login: Login) -> bool:
        """Проверяет, занят ли логин."""
        query = select(exists().where(orm.User.login == login.value))
        return await self._session.scalar(query) is True

    async def save(self, user: User) -> None:
        """Сохраняет изменения существующего пользователя."""
        if user.id is None:
            raise ValueError("Нельзя сохранить пользователя без id")
        row = await self._session.get(orm.User, user.id)
        if row is None:
            raise NotFoundError(f"Пользователь с id={user.id} не найден")
        row.login = user.login.value
        row.user_name = user.user_name.value
        row.password_hash = user.password_hash.value
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError("Пользователь с таким логином уже существует") from exc
