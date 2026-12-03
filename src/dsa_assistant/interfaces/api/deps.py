"""Зависимости FastAPI: контейнер, аутентификация и фабрики use case'ов."""

from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dsa_assistant.application.chat.use_cases import (
    CreateChat,
    DeleteChat,
    GetChat,
    ListChats,
    ListTrash,
    RenameChat,
    RestoreChat,
)
from dsa_assistant.application.common.errors import (
    InvalidTokenError,
    ServiceUnavailableError,
)
from dsa_assistant.application.message.list_messages import ListMessages
from dsa_assistant.application.message.send_message import SendMessage
from dsa_assistant.application.user.use_cases import (
    ChangePassword,
    GetProfile,
    LoginUser,
    RegisterUser,
    UpdateProfile,
)
from dsa_assistant.domain.common.ids import UserId
from dsa_assistant.interfaces.api.container import Container

_bearer = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    """Возвращает контейнер зависимостей из состояния приложения."""
    return cast(Container, request.app.state.container)


ContainerDep = Annotated[Container, Depends(get_container)]


def get_current_user_id(
    container: ContainerDep,
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> UserId:
    """Проверяет Bearer-токен или HttpOnly-cookie и возвращает пользователя."""
    if credentials is not None:
        return container.token_service.verify(credentials.credentials)

    token = request.cookies.get(container.settings.auth_cookie_name)
    if not token:
        raise InvalidTokenError("Требуется авторизация")
    return container.token_service.verify(token)


CurrentUserId = Annotated[UserId, Depends(get_current_user_id)]


def get_register_user(container: ContainerDep) -> RegisterUser:
    return RegisterUser(
        container.uow_factory,
        container.password_hasher,
        container.token_service,
    )


def get_login_user(container: ContainerDep) -> LoginUser:
    return LoginUser(
        container.uow_factory,
        container.password_hasher,
        container.token_service,
    )


def get_profile(container: ContainerDep) -> GetProfile:
    return GetProfile(container.uow_factory)


def get_update_profile(container: ContainerDep) -> UpdateProfile:
    return UpdateProfile(container.uow_factory)


def get_change_password(container: ContainerDep) -> ChangePassword:
    return ChangePassword(container.uow_factory, container.password_hasher)


def get_create_chat(container: ContainerDep) -> CreateChat:
    return CreateChat(container.uow_factory)


def get_list_chats(container: ContainerDep) -> ListChats:
    return ListChats(container.uow_factory)


def get_get_chat(container: ContainerDep) -> GetChat:
    return GetChat(container.uow_factory)


def get_rename_chat(container: ContainerDep) -> RenameChat:
    return RenameChat(container.uow_factory)


def get_delete_chat(container: ContainerDep) -> DeleteChat:
    return DeleteChat(container.uow_factory)


def get_restore_chat(container: ContainerDep) -> RestoreChat:
    """Возвращает сценарий восстановления удалённого диалога из корзины."""
    return RestoreChat(container.uow_factory)


def get_list_trash(container: ContainerDep) -> ListTrash:
    """Возвращает сценарий просмотра корзины."""
    return ListTrash(container.uow_factory)


def get_list_messages(container: ContainerDep) -> ListMessages:
    return ListMessages(container.uow_factory)


def get_send_message(container: ContainerDep) -> SendMessage:
    """Собирает сценарий отправки сообщения, требуя настроенного ассистента."""
    if container.assistant_gateway is None or container.assistant_queue is None:
        raise ServiceUnavailableError("Ассистент временно недоступен")
    return SendMessage(
        container.uow_factory,
        container.assistant_gateway,
        container.assistant_queue,
    )
