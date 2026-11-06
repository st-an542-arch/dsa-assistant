"""Единый формат ошибок HTTP API и их обработчики."""

from collections.abc import Mapping, Sequence
from typing import Any, cast

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from dsa_assistant.application.common.errors import (
    ApplicationError,
    ErrorCode,
    error_code,
)
from dsa_assistant.domain.common.errors import DomainError
from dsa_assistant.infra.logging import get_logger

logger = get_logger(__name__)

_INTERNAL_ERROR_MESSAGE = "Внутренняя ошибка сервера"
_VALIDATION_ERROR_MESSAGE = "Ошибка валидации запроса"

_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.CONFLICT: 409,
    ErrorCode.PERMISSION_DENIED: 403,
    ErrorCode.AUTHENTICATION_FAILED: 401,
    ErrorCode.INVALID_TOKEN: 401,
    ErrorCode.QUEUE_FULL: 503,
    ErrorCode.QUEUE_TIMEOUT: 503,
    ErrorCode.ASSISTANT_UNAVAILABLE: 503,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
    ErrorCode.INTERNAL_ERROR: 500,
}

_STATUS_CODE_BY_HTTP_STATUS: dict[int, ErrorCode] = {
    400: ErrorCode.VALIDATION_ERROR,
    401: ErrorCode.INVALID_TOKEN,
    403: ErrorCode.PERMISSION_DENIED,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.VALIDATION_ERROR,
    409: ErrorCode.CONFLICT,
    422: ErrorCode.VALIDATION_ERROR,
    503: ErrorCode.SERVICE_UNAVAILABLE,
}


def _json_response(
    status_code: int,
    code: ErrorCode,
    message: str,
    details: Sequence[Mapping[str, Any]] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Собирает ответ об ошибке в едином формате."""
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code.value,
            "message": message,
            "details": [dict(detail) for detail in details],
        },
        headers=headers,
    )


def _unauthorized_headers(status_code: int) -> dict[str, str] | None:
    if status_code == 401:
        return {"WWW-Authenticate": "Bearer"}
    return None


async def application_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Преобразует ошибку слоя приложения в HTTP-ответ."""
    application_error = cast(ApplicationError, exc)
    status_code = _STATUS_BY_CODE.get(application_error.code, 500)
    message = (
        _INTERNAL_ERROR_MESSAGE
        if application_error.code is ErrorCode.INTERNAL_ERROR
        else str(application_error)
    )
    return _json_response(
        status_code,
        application_error.code,
        message,
        headers=_unauthorized_headers(status_code),
    )


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Преобразует доменную ошибку в HTTP-ответ."""
    domain_error = cast(DomainError, exc)
    code = error_code(domain_error)
    status_code = _STATUS_BY_CODE.get(code, 500)
    message = _INTERNAL_ERROR_MESSAGE if code is ErrorCode.INTERNAL_ERROR else str(domain_error)
    return _json_response(status_code, code, message)


async def request_validation_error_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Преобразует ошибку валидации Pydantic в единый формат."""
    validation_error = cast(RequestValidationError, exc)
    details: list[dict[str, Any]] = [
        {
            "loc": list(error.get("loc", ())),
            "msg": error.get("msg", ""),
            "type": error.get("type", ""),
        }
        for error in validation_error.errors()
    ]
    return _json_response(
        422,
        ErrorCode.VALIDATION_ERROR,
        _VALIDATION_ERROR_MESSAGE,
        details,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Приводит стандартные HTTP-исключения Starlette к единому формату."""
    http_error = cast(StarletteHTTPException, exc)
    status_code = http_error.status_code
    code = _STATUS_CODE_BY_HTTP_STATUS.get(status_code, ErrorCode.INTERNAL_ERROR)
    message = _INTERNAL_ERROR_MESSAGE if status_code >= 500 else str(http_error.detail)
    headers = dict(http_error.headers) if http_error.headers is not None else None
    if status_code == 401 and headers is None:
        headers = {"WWW-Authenticate": "Bearer"}
    return _json_response(status_code, code, message, headers=headers)


async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Скрывает внутренние детали необработанной ошибки от клиента."""
    logger.exception("Необработанная ошибка при обработке запроса")
    request_id = getattr(request.state, "request_id", None)
    headers = {"X-Request-ID": request_id} if isinstance(request_id, str) else None
    return _json_response(
        500,
        ErrorCode.INTERNAL_ERROR,
        _INTERNAL_ERROR_MESSAGE,
        headers=headers,
    )
