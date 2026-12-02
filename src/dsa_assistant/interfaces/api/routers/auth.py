"""Эндпоинты регистрации, входа и выхода."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from dsa_assistant.application.user.dto import LoginCommand, RegisterUserCommand
from dsa_assistant.application.user.use_cases import LoginUser, RegisterUser
from dsa_assistant.interfaces.api.deps import ContainerDep, get_login_user, get_register_user
from dsa_assistant.interfaces.api.schemas import AuthResponse, LoginRequest, RegisterRequest
from dsa_assistant.settings import Settings

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookie(response: Response, token: str, settings: Settings) -> None:
    """Кладёт access-токен в HttpOnly-cookie, недоступную JavaScript."""
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=settings.access_token_ttl_minutes * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookie(response: Response, settings: Settings) -> None:
    """Удаляет cookie сессии."""
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    request: RegisterRequest,
    response: Response,
    container: ContainerDep,
    use_case: Annotated[RegisterUser, Depends(get_register_user)],
) -> AuthResponse:
    """Регистрирует пользователя, выпускает токен и открывает сессию."""
    result = await use_case(
        RegisterUserCommand(
            login=request.login,
            user_name=request.user_name,
            password=request.password,
        )
    )
    _set_auth_cookie(response, result.access_token, container.settings)
    return AuthResponse.from_result(result)


@router.post("/login", response_model=AuthResponse)
async def login(
    request: LoginRequest,
    response: Response,
    container: ContainerDep,
    use_case: Annotated[LoginUser, Depends(get_login_user)],
) -> AuthResponse:
    """Проверяет учётные данные и открывает сессию в cookie."""
    result = await use_case(LoginCommand(login=request.login, password=request.password))
    _set_auth_cookie(response, result.access_token, container.settings)
    return AuthResponse.from_result(result)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, container: ContainerDep) -> None:
    """Завершает сессию: удаляет cookie с токеном."""
    _clear_auth_cookie(response, container.settings)
