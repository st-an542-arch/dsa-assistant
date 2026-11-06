"""Эндпоинты профиля текущего пользователя."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from dsa_assistant.application.user.dto import (
    ChangePasswordCommand,
    GetProfileQuery,
    UpdateProfileCommand,
)
from dsa_assistant.application.user.use_cases import (
    ChangePassword,
    GetProfile,
    UpdateProfile,
)
from dsa_assistant.interfaces.api.deps import (
    CurrentUserId,
    get_change_password,
    get_profile,
    get_update_profile,
)
from dsa_assistant.interfaces.api.schemas import (
    ChangePasswordRequest,
    UpdateProfileRequest,
    UserResponse,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_me(
    actor_id: CurrentUserId,
    use_case: Annotated[GetProfile, Depends(get_profile)],
) -> UserResponse:
    """Возвращает профиль текущего пользователя."""
    profile = await use_case(GetProfileQuery(actor_id=actor_id))
    return UserResponse.from_profile(profile)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    request: UpdateProfileRequest,
    actor_id: CurrentUserId,
    use_case: Annotated[UpdateProfile, Depends(get_update_profile)],
) -> UserResponse:
    """Изменяет отображаемое имя текущего пользователя."""
    profile = await use_case(UpdateProfileCommand(actor_id=actor_id, user_name=request.user_name))
    return UserResponse.from_profile(profile)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: ChangePasswordRequest,
    actor_id: CurrentUserId,
    use_case: Annotated[ChangePassword, Depends(get_change_password)],
) -> Response:
    """Меняет пароль после проверки текущего."""
    await use_case(
        ChangePasswordCommand(
            actor_id=actor_id,
            current_password=request.current_password,
            new_password=request.new_password,
        )
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
