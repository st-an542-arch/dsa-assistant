"""Сущность диалога."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

from dsa_assistant.domain.chat.value_objects import ChatTitle
from dsa_assistant.domain.common.ids import ChatId, UserId
from dsa_assistant.domain.common.time import utc_now


@dataclass(slots=True)
class Chat:
    """Диалог пользователя с ассистентом."""

    id: ChatId | None
    user_id: UserId
    title: ChatTitle
    created_at: datetime
    updated_at: datetime

    @classmethod
    def create(
        cls,
        *,
        user_id: UserId,
        title: ChatTitle | None = None,
        now: datetime | None = None,
    ) -> Self:
        """Создаёт диалог; по умолчанию — с названием «Новый диалог»."""
        moment = now if now is not None else utc_now()
        return cls(
            id=None,
            user_id=user_id,
            title=title if title is not None else ChatTitle.default(),
            created_at=moment,
            updated_at=moment,
        )

    def rename(self, title: ChatTitle, *, now: datetime | None = None) -> None:
        """Переименовывает диалог и отмечает время изменения."""
        self.title = title
        self.touch(now=now)

    def touch(self, *, now: datetime | None = None) -> None:
        """Обновляет время последнего изменения."""
        self.updated_at = now if now is not None else utc_now()


@dataclass(frozen=True, slots=True)
class DeletedChat:
    """Удалённый диалог в корзине вместе со временем удаления."""

    chat: Chat
    deleted_at: datetime
