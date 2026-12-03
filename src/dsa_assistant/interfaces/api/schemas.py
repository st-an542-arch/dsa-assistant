"""Pydantic-схемы запросов и ответов HTTP API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from dsa_assistant.application.chat.dto import ChatView, TrashChatView
from dsa_assistant.application.message.dto import MessageView
from dsa_assistant.application.user.dto import AuthResult, UserProfile
from dsa_assistant.domain.message.enums import MessageRole


class UserResponse(BaseModel):
    """Публичные данные пользователя."""

    id: int
    login: str
    user_name: str
    created_at: datetime

    @classmethod
    def from_profile(cls, profile: UserProfile) -> "UserResponse":
        """Создаёт ответ из профиля приложения."""
        return cls(
            id=int(profile.id),
            login=profile.login,
            user_name=profile.user_name,
            created_at=profile.created_at,
        )


class AuthResponse(BaseModel):
    """Результат регистрации или входа."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse

    @classmethod
    def from_result(cls, result: AuthResult) -> "AuthResponse":
        """Создаёт ответ из результата сценария аутентификации."""
        return cls(
            access_token=result.access_token,
            user=UserResponse.from_profile(result.user),
        )


class RegisterRequest(BaseModel):
    """Запрос регистрации."""

    login: str = Field(min_length=3, max_length=50)
    user_name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Запрос входа."""

    login: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    """Запрос изменения отображаемого имени."""

    user_name: str = Field(min_length=1, max_length=50)


class ChangePasswordRequest(BaseModel):
    """Запрос смены пароля."""

    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ChatResponse(BaseModel):
    """Данные диалога."""

    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_view(cls, view: ChatView) -> "ChatResponse":
        """Создаёт ответ из представления диалога."""
        return cls(
            id=int(view.id),
            title=view.title,
            created_at=view.created_at,
            updated_at=view.updated_at,
        )


class TrashChatResponse(ChatResponse):
    """Удалённый диалог в корзине с временем удаления."""

    deleted_at: datetime

    @classmethod
    def from_trash_view(cls, view: TrashChatView) -> "TrashChatResponse":
        """Создаёт ответ из представления корзины."""
        return cls(
            id=int(view.id),
            title=view.title,
            created_at=view.created_at,
            updated_at=view.updated_at,
            deleted_at=view.deleted_at,
        )


class CreateChatRequest(BaseModel):
    """Запрос создания диалога."""

    title: str | None = Field(default=None, min_length=1, max_length=255)


class RenameChatRequest(BaseModel):
    """Запрос переименования диалога."""

    title: str = Field(min_length=1, max_length=255)


class MessageResponse(BaseModel):
    """Данные сообщения."""

    id: int
    chat_id: int
    role: MessageRole
    content: str
    created_at: datetime
    metadata: dict[str, Any]

    @classmethod
    def from_view(cls, view: MessageView) -> "MessageResponse":
        """Создаёт ответ из представления сообщения."""
        return cls(
            id=int(view.id),
            chat_id=int(view.chat_id),
            role=view.role,
            content=view.content,
            created_at=view.created_at,
            metadata=dict(view.metadata),
        )


class SendMessageRequest(BaseModel):
    """Запрос отправки сообщения ассистенту."""

    content: str = Field(min_length=1, max_length=8000)


class ErrorResponse(BaseModel):
    """Единый формат ошибки API."""

    code: str
    message: str
    details: list[dict[str, Any]] = Field(default_factory=list)


class ReadinessResponse(BaseModel):
    """Результат проверки готовности приложения."""

    status: Literal["ok", "unavailable"]
    checks: dict[str, str]
