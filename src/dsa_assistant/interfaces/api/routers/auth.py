"""Эндпоинты регистрации и входа."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from dsa_assistant.application.user.dto import LoginCommand, RegisterUserCommand
from dsa_assistant.application.user.use_cases import LoginUser, RegisterUser
from dsa_assistant.interfaces.api.deps import get_login_user, get_register_user
from dsa_assistant.interfaces.api.schemas import AuthResponse, LoginRequest, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    request: RegisterRequest,
    use_case: Annotated[RegisterUser, Depends(get_register_user)],
) -> AuthResponse:
    """Регистрирует пользователя и выпускает access-токен."""
    result = await use_case(
        RegisterUserCommand(
            login=request.login,
            user_name=request.user_name,
            password=request.password,
        )
    )
    return AuthResponse.from_result(result)


@router.post("/login", response_model=AuthResponse)
async def login(
    request: LoginRequest,
    use_case: Annotated[LoginUser, Depends(get_login_user)],
) -> AuthResponse:
    """Проверяет учётные данные и выпускает access-токен."""
    result = await use_case(LoginCommand(login=request.login, password=request.password))
    return AuthResponse.from_result(result)
