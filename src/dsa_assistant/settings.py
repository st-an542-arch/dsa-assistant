"""Настройки приложения: конфигурация из переменных окружения и файла .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Файл .env ищем в корне проекта (2 уровня выше: dsa_assistant -> src -> корень),
# чтобы настройки не зависели от текущей рабочей директории
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_DEFAULT_STUB_ANSWER = (
    "Это ответ заглушки ассистента. Здесь появится объяснение идеи решения, "
    "оценка сложности по времени и памяти, а также пример кода. "
    "Подключите локальную модель, чтобы получать настоящие ответы."
)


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
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant"

    # JWT: секрет обязательно заменить в проде
    jwt_secret: str = "dev-secret-change-me-in-production-32"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = Field(default=30, ge=1)

    # Сессия браузера: токен кладётся в HttpOnly-cookie, а не в localStorage
    auth_cookie_name: str = "access_token"
    auth_cookie_secure: bool = False

    # HTTP API
    api_prefix: str = "/api"
    cors_origins: list[str] = Field(default_factory=list)

    # Логирование: text — локально, json — Docker/прод
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"

    # Ассистент: stub — заглушка, local — Qwen2.5-Coder + LoRA, off/none — отключён
    assistant_backend: str = "stub"
    assistant_max_concurrent: int = Field(default=1, ge=1)
    assistant_queue_limit: int = Field(default=100, ge=0)
    assistant_queue_timeout_seconds: float = Field(default=60.0, gt=0)
    assistant_stub_answer: str = _DEFAULT_STUB_ANSWER
    assistant_stub_chunk_delay_seconds: float = Field(default=0.0, ge=0)

    # Локальная модель (assistant_backend=local): Qwen2.5-Coder + LoRA
    assistant_hf_token: str | None = None
    assistant_model_dir: str | None = None
    assistant_max_new_tokens: int = Field(default=512, ge=1)
    assistant_temperature: float = Field(default=0.6, ge=0.0, le=2.0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Возвращает закэшированные настройки приложения."""
    return Settings()
