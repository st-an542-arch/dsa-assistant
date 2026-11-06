"""Тесты JWT-сервиса access-токенов."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from dsa_assistant.application.common.errors import InvalidTokenError
from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.infra.security.tokens import JwtAccessTokenService

SECRET = "test-secret-that-is-long-enough-for-hs256"
USER_ID = UserId(42)


def make_service(
    *,
    secret: str = SECRET,
    algorithm: str = "HS256",
    ttl: timedelta = timedelta(minutes=30),
) -> JwtAccessTokenService:
    """Строит сервис токенов с заданными параметрами."""
    return JwtAccessTokenService(secret, algorithm=algorithm, ttl=ttl)


def make_payload(**overrides: Any) -> dict[str, Any]:
    """Строит валидный payload и применяет переопределения."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(USER_ID),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "access",
    }
    payload.update(overrides)
    return payload


def encode(payload: dict[str, Any], *, secret: str = SECRET, algorithm: str = "HS256") -> str:
    """Кодирует payload в JWT."""
    return jwt.encode(payload, secret, algorithm=algorithm)


def test_issue_and_verify_returns_user_id() -> None:
    """Выпущенный токен проверяется и возвращает исходного пользователя."""
    service = make_service()

    token = service.issue(USER_ID)

    assert service.verify(token) == USER_ID


def test_issued_token_contains_expected_claims() -> None:
    """В токене есть sub, iat, exp и type=access."""
    service = make_service(ttl=timedelta(minutes=15))

    token = service.issue(USER_ID)
    payload = jwt.decode(
        token,
        SECRET,
        algorithms=["HS256"],
        options={"verify_exp": False},
    )

    assert payload["sub"] == str(USER_ID)
    assert payload["type"] == "access"
    assert "iat" in payload
    assert payload["exp"] > payload["iat"]


def test_verify_rejects_expired_token() -> None:
    """Просроченный токен отклоняется."""
    service = make_service(ttl=timedelta(seconds=-1))

    token = service.issue(USER_ID)

    with pytest.raises(InvalidTokenError):
        service.verify(token)


def test_verify_rejects_wrong_secret() -> None:
    """Токен, подписанный другим секретом, отклоняется."""
    token = make_service(secret="other-secret-that-is-long-enough-for-hs256").issue(USER_ID)

    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_verify_rejects_malformed_token() -> None:
    """Строка, не являющаяся JWT, отклоняется."""
    with pytest.raises(InvalidTokenError):
        make_service().verify("not-a-token")


def test_verify_rejects_missing_sub() -> None:
    """Токен без sub отклоняется."""
    payload = make_payload()
    payload.pop("sub")
    token = encode(payload)

    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_verify_rejects_missing_exp() -> None:
    """Токен без exp отклоняется."""
    payload = make_payload()
    payload.pop("exp")
    token = encode(payload)

    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_verify_rejects_non_numeric_sub() -> None:
    """Нечисловой sub отклоняется."""
    token = encode(make_payload(sub="user-42"))

    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_verify_rejects_non_positive_sub() -> None:
    """Нулевой и отрицательный sub отклоняются."""
    service = make_service()

    for subject in ("0", "-1"):
        token = encode(make_payload(sub=subject))
        with pytest.raises(InvalidTokenError):
            service.verify(token)


def test_verify_rejects_other_algorithm() -> None:
    """Токен с другим алгоритмом подписи отклоняется."""
    secret = "x" * 64
    token = encode(make_payload(), secret=secret, algorithm="HS512")

    with pytest.raises(InvalidTokenError):
        make_service(secret=secret).verify(token)


def test_verify_rejects_non_access_token_type() -> None:
    """Токен другого типа отклоняется."""
    token = encode(make_payload(type="refresh"))

    with pytest.raises(InvalidTokenError):
        make_service().verify(token)
