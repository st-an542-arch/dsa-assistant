"""Заглушка DI для хэширования паролей.

Реализацию argon2id добавит отдельный владелец. До этого методы бросают
ServiceUnavailableError, чтобы auth-эндпоинты возвращали 503.
"""

from dsa_assistant.application.common.errors import ServiceUnavailableError
from dsa_assistant.application.common.security import PasswordHasher
from dsa_assistant.domain.user.value_objects import PasswordHash

_UNAVAILABLE_MESSAGE = "Хэширование паролей ещё не настроено"


class _UnavailablePasswordHasher(PasswordHasher):
    """Заглушка, сообщающая о ненастроенном хэшировании."""

    async def hash(self, password: str) -> PasswordHash:
        """Всегда сообщает, что хэширование недоступно."""
        raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)

    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        """Всегда сообщает, что проверка пароля недоступна."""
        raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)


def get_password_hasher() -> PasswordHasher:
    """Возвращает заглушку; будет заменена реализацией argon2id."""
    return _UnavailablePasswordHasher()
