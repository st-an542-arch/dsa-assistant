"""Сущность сообщения."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Self

from dsa_assistant.domain.common.ids import ChatId, MessageId
from dsa_assistant.domain.common.time import utc_now
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.domain.message.value_objects import MessageContent


@dataclass(slots=True)
class Message:
    """Сообщение в диалоге."""

    id: MessageId | None
    chat_id: ChatId
    role: MessageRole
    content: MessageContent
    created_at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        chat_id: ChatId,
        role: MessageRole,
        content: MessageContent,
        metadata: Mapping[str, Any] | None = None,
        created_at: datetime | None = None,
    ) -> Self:
        """Создаёт сообщение, проставляя время создания."""
        return cls(
            id=None,
            chat_id=chat_id,
            role=role,
            content=content,
            created_at=created_at if created_at is not None else utc_now(),
            metadata=dict(metadata) if metadata is not None else {},
        )
