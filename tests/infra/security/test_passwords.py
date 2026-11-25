"""Тесты хэширования паролей Argon2id."""

from dsa_assistant.domain.user.value_objects import PasswordHash
from dsa_assistant.infra.security.passwords import get_password_hasher

PASSWORD = "password1"


async def test_hash_returns_argon2id_digest() -> None:
    """Хэш хранится в формате Argon2id и не содержит исходный пароль."""
    digest = await get_password_hasher().hash(PASSWORD)

    assert digest.value.startswith("$argon2id$")
    assert PASSWORD not in digest.value
    assert len(digest.value) <= 255


async def test_hash_uses_unique_salt() -> None:
    """Одинаковые пароли получают разные хэши за счёт случайной соли."""
    hasher = get_password_hasher()

    first = await hasher.hash(PASSWORD)
    second = await hasher.hash(PASSWORD)

    assert first.value != second.value


async def test_verify_accepts_correct_password() -> None:
    """Правильный пароль проходит проверку."""
    hasher = get_password_hasher()
    digest = await hasher.hash(PASSWORD)

    assert await hasher.verify(PASSWORD, digest) is True


async def test_verify_rejects_wrong_password() -> None:
    """Неправильный пароль не проходит проверку."""
    hasher = get_password_hasher()
    digest = await hasher.hash(PASSWORD)

    assert await hasher.verify("password2", digest) is False


async def test_verify_rejects_malformed_hash() -> None:
    """Повреждённый хэш не открывает доступ и не бросает исключение."""
    assert await get_password_hasher().verify(PASSWORD, PasswordHash("hash")) is False


async def test_verify_rejects_non_ascii_hash() -> None:
    """Хэш с посторонними символами считается недействительным."""
    assert await get_password_hasher().verify(PASSWORD, PasswordHash("$argon2id$хеш")) is False
