"""Контейнер зависимостей HTTP API."""

from dataclasses import dataclass
from datetime import timedelta

from dsa_assistant.application.common.health import DatabasePing
from dsa_assistant.application.common.security import AccessTokenService, PasswordHasher
from dsa_assistant.application.common.uow import UnitOfWorkFactory
from dsa_assistant.application.message.ports import AssistantGateway, AssistantQueue
from dsa_assistant.infra.assistant.factory import build_assistant
from dsa_assistant.infra.db.session import get_session_factory, ping_database
from dsa_assistant.infra.db.uow import SqlAlchemyUnitOfWorkFactory
from dsa_assistant.infra.security.passwords import get_password_hasher
from dsa_assistant.infra.security.tokens import JwtAccessTokenService
from dsa_assistant.settings import Settings, get_settings


@dataclass(frozen=True, slots=True)
class Container:
    """Набор внешних зависимостей приложения."""

    settings: Settings
    uow_factory: UnitOfWorkFactory
    token_service: AccessTokenService
    password_hasher: PasswordHasher
    db_ping: DatabasePing
    assistant_gateway: AssistantGateway | None = None
    assistant_queue: AssistantQueue | None = None


def build_container() -> Container:
    """Собирает контейнер из настроек и инфраструктурных реализаций."""
    settings = get_settings()
    assistant = build_assistant(settings)
    gateway, queue = assistant if assistant is not None else (None, None)
    return Container(
        settings=settings,
        uow_factory=SqlAlchemyUnitOfWorkFactory(get_session_factory()),
        token_service=JwtAccessTokenService(
            settings.jwt_secret,
            algorithm=settings.jwt_algorithm,
            ttl=timedelta(minutes=settings.access_token_ttl_minutes),
        ),
        password_hasher=get_password_hasher(),
        db_ping=ping_database,
        assistant_gateway=gateway,
        assistant_queue=queue,
    )
