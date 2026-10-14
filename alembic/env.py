"""Окружение Alembic: асинхронное выполнение миграций через asyncpg."""

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# Позволяет импортировать пакет dsa_assistant из каталога src
# (проект uv-virtual и не устанавливается как пакет)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dsa_assistant.infra.db import models as _models  # noqa: F401  (регистрация моделей)
from dsa_assistant.infra.db.base import Base
from dsa_assistant.infra.settings import get_settings

config = context.config

# Настройка логирования Alembic
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Метаданные моделей — источник для автогенерации миграций
target_metadata = Base.metadata

# Единый источник URL: настройки приложения (переменная окружения DATABASE_URL или .env)
# (экранируем %, т.к. ConfigParser интерпретирует его как интерполяцию)
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))


def run_migrations_offline() -> None:
    """Генерация SQL-скрипта миграций без подключения к базе данных."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Выполнение миграций на переданном подключении."""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Асинхронное подключение к базе и выполнение миграций."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Запуск миграций в «онлайн»-режиме (с реальным подключением)."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
