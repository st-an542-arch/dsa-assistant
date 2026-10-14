"""Настройки приложения: конфигурация из переменных окружения и файла .env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Файл .env ищем в корне проекта (3 уровня выше: infra -> dsa_assistant -> src -> корень),
# чтобы настройки не зависели от текущей рабочей директории
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Настройки приложения.

    Значения берутся в порядке приоритета:
    переменные окружения -> файл .env -> значения по умолчанию.
    """

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # URL базы данных (DATABASE_URL в окружении или в .env)
    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant"
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Возвращает закэшированные настройки приложения."""
    return Settings()
