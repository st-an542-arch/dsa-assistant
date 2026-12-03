"""Сборка FastAPI-приложения."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from dsa_assistant.application.chat.use_cases import PurgeTrash
from dsa_assistant.application.common.errors import ApplicationError
from dsa_assistant.domain.common.errors import DomainError
from dsa_assistant.infra.logging import configure_logging
from dsa_assistant.interfaces.api.container import Container, build_container
from dsa_assistant.interfaces.api.errors import (
    application_error_handler,
    domain_error_handler,
    http_exception_handler,
    internal_error_handler,
    request_validation_error_handler,
)
from dsa_assistant.interfaces.api.middleware import RequestContextMiddleware
from dsa_assistant.interfaces.api.routers import auth, chats, health, messages, users
from dsa_assistant.interfaces.api.trash_cleanup import cleanup_trash_periodically


def create_app(container: Container | None = None) -> FastAPI:
    """Создаёт приложение с роутерами, CORS и обработчиками ошибок."""
    resolved = container if container is not None else build_container()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved.settings.log_level, resolved.settings.log_format)
        purge = PurgeTrash(resolved.uow_factory)
        cleanup = asyncio.create_task(cleanup_trash_periodically(purge))
        try:
            yield
        finally:
            cleanup.cancel()
            await asyncio.gather(cleanup, return_exceptions=True)

    app = FastAPI(title="DSA Assistant API", version="0.1.0", lifespan=lifespan)
    app.state.container = resolved

    if resolved.settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved.settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Starlette вставляет middleware в начало списка, поэтому добавленный
    # последним RequestContext оказывается внешним: X-Request-ID и access-log
    # получают и CORS preflight, и обычные ответы.
    app.add_middleware(RequestContextMiddleware)

    app.add_exception_handler(ApplicationError, application_error_handler)
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, internal_error_handler)

    prefix = resolved.settings.api_prefix.rstrip("/")
    app.include_router(health.router)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(users.router, prefix=prefix)
    app.include_router(chats.router, prefix=prefix)
    app.include_router(messages.router, prefix=prefix)
    return app


app = create_app()
