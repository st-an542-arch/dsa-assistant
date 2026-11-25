"""Хэширование паролей алгоритмом Argon2id.

Пароль не хранится и не логируется в открытом виде: в БД попадает только
строка Argon2id, содержащая соль и параметры алгоритма. Хэширование и
проверка выполняются в рабочем потоке, чтобы не блокировать цикл событий
FastAPI, а число одновременных вычислений ограничено по памяти.
"""

import asyncio
import os
import threading
from typing import Final

from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type, hash_secret, verify_secret

from dsa_assistant.application.common.security import PasswordHasher
from dsa_assistant.domain.user.value_objects import PasswordHash

# Параметры Argon2id: ~64 МиБ памяти и три прохода. Строка хэша с солью
# занимает около 100 символов и помещается в users.password_hash (255).
_TIME_COST: Final = 3
_MEMORY_COST_KIB: Final = 64 * 1024
_PARALLELISM: Final = 4
_HASH_LENGTH: Final = 32
_SALT_LENGTH: Final = 16

# Один хэш Argon2id занимает ~64 МиБ, поэтому одновременно выполняем не более
# двух: это ограничивает пиковую память процесса ~128 МиБ даже при всплеске
# запросов на вход.
_MAX_CONCURRENT_HASHES: Final = 2
_SLOTS = threading.BoundedSemaphore(_MAX_CONCURRENT_HASHES)

_ARGON2ID = Type.ID


def _hash_sync(password: str) -> str:
    """Считает Argon2id-хэш со случайной солью (блокирующая операция)."""
    with _SLOTS:
        digest = hash_secret(
            secret=password.encode("utf-8"),
            salt=os.urandom(_SALT_LENGTH),
            time_cost=_TIME_COST,
            memory_cost=_MEMORY_COST_KIB,
            parallelism=_PARALLELISM,
            hash_len=_HASH_LENGTH,
            type=_ARGON2ID,
        )
    return digest.decode("ascii")


def _verify_sync(password: str, encoded_hash: str) -> bool:
    """Проверяет пароль по сохранённому хэшу (блокирующая операция)."""
    with _SLOTS:
        try:
            return verify_secret(
                encoded_hash.encode("ascii"),
                password.encode("utf-8"),
                _ARGON2ID,
            )
        except (InvalidHashError, VerificationError, UnicodeEncodeError, ValueError):
            # Повреждённый или чужой формат хэша не должен открывать доступ
            # и не должен превращаться в 500 для клиента.
            return False


class Argon2PasswordHasher(PasswordHasher):
    """Хэширует пароли Argon2id и сверяет их без раскрытия значения."""

    async def hash(self, password: str) -> PasswordHash:
        """Возвращает Argon2id-хэш пароля со случайной солью."""
        digest = await asyncio.to_thread(_hash_sync, password)
        return PasswordHash(digest)

    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        """Возвращает True, только если пароль соответствует сохранённому хэшу."""
        return await asyncio.to_thread(_verify_sync, password, password_hash.value)


def get_password_hasher() -> PasswordHasher:
    """Возвращает хэшер паролей на основе Argon2id."""
    return Argon2PasswordHasher()
