"""Слой доступа к базе данных: модели, движок, сессии и единица работы."""

from dsa_assistant.infra.db.base import NAMING_CONVENTION, Base
from dsa_assistant.infra.db.repositories import (
    SqlAlchemyChatRepository,
    SqlAlchemyMessageRepository,
    SqlAlchemyUserRepository,
)
from dsa_assistant.infra.db.session import get_engine, get_session, get_session_factory
from dsa_assistant.infra.db.uow import (
    SqlAlchemyUnitOfWork,
    SqlAlchemyUnitOfWorkFactory,
)

__all__ = [
    "NAMING_CONVENTION",
    "Base",
    "SqlAlchemyChatRepository",
    "SqlAlchemyMessageRepository",
    "SqlAlchemyUnitOfWork",
    "SqlAlchemyUnitOfWorkFactory",
    "SqlAlchemyUserRepository",
    "get_engine",
    "get_session",
    "get_session_factory",
]
