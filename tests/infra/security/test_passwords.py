"""Тесты заглушки хэширования паролей."""

import pytest

from dsa_assistant.application.common.errors import ServiceUnavailableError
from dsa_assistant.domain.user.value_objects import PasswordHash
from dsa_assistant.infra.security.passwords import get_password_hasher


async def test_hash_reports_unavailable() -> None:
    """Заглушка не реализует хэширование и сообщает об этом."""
    with pytest.raises(ServiceUnavailableError):
        await get_password_hasher().hash("password1")


async def test_verify_reports_unavailable() -> None:
    """Заглушка не реализует проверку пароля и сообщает об этом."""
    with pytest.raises(ServiceUnavailableError):
        await get_password_hasher().verify("password1", PasswordHash("hash"))
