"""JWT-сервис access-токенов."""

from datetime import UTC, datetime, timedelta

import jwt
from jwt import InvalidTokenError as JwtInvalidTokenError

from dsa_assistant.application.common.errors import InvalidTokenError
from dsa_assistant.application.common.security import AccessTokenService
from dsa_assistant.domain.common.ids import UserId

_TOKEN_TYPE = "access"
_INVALID_TOKEN_MESSAGE = "Недействительный токен"


class JwtAccessTokenService(AccessTokenService):
    """Выпускает и проверяет подписанные access-токены."""

    def __init__(
        self,
        secret: str,
        algorithm: str = "HS256",
        ttl: timedelta = timedelta(minutes=30),
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self._ttl = ttl

    def issue(self, user_id: UserId) -> str:
        """Выпускает access-токен с субъектом-идентификатором пользователя."""
        now = datetime.now(UTC)
        payload = {
            "sub": str(user_id),
            "iat": now,
            "exp": now + self._ttl,
            "type": _TOKEN_TYPE,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def verify(self, token: str) -> UserId:
        """Проверяет подпись, срок и тип токена и возвращает пользователя."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                options={"require": ["exp", "sub"]},
            )
        except JwtInvalidTokenError as exc:
            raise InvalidTokenError(_INVALID_TOKEN_MESSAGE) from exc

        if payload.get("type") != _TOKEN_TYPE:
            raise InvalidTokenError(_INVALID_TOKEN_MESSAGE)

        subject = payload.get("sub")
        if not isinstance(subject, str):
            raise InvalidTokenError(_INVALID_TOKEN_MESSAGE)
        try:
            user_id = UserId(int(subject))
        except (TypeError, ValueError) as exc:
            raise InvalidTokenError(_INVALID_TOKEN_MESSAGE) from exc
        if user_id <= 0:
            raise InvalidTokenError(_INVALID_TOKEN_MESSAGE)
        return user_id
