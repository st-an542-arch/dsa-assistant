"""Порты ассистента и очереди запросов к нему."""

from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from dsa_assistant.domain.message.enums import MessageRole


@dataclass(frozen=True, slots=True)
class AssistantTurn:
    """Одна реплика в истории, передаваемой ассистенту."""

    role: MessageRole
    content: str


@dataclass(frozen=True, slots=True)
class AssistantChunk:
    """Фрагмент потокового ответа ассистента."""

    text: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


class AssistantGateway(Protocol):
    """Потоковый клиент ассистента."""

    def stream(self, turns: Sequence[AssistantTurn]) -> AsyncIterator[AssistantChunk]:
        """Возвращает поток фрагментов ответа на переданную историю."""
        ...


@dataclass(frozen=True, slots=True)
class QueueUpdate:
    """Изменение состояния запроса в очереди."""

    position: int
    acquired: bool


class AssistantLease(Protocol):
    """Место запроса в очереди ассистента."""

    def updates(self) -> AsyncIterator[QueueUpdate]:
        """Сообщает позицию запроса и выдаёт слот ассистента."""
        ...

    async def release(self) -> None:
        """Снимает запрос с ожидания или освобождает слот; идемпотентно."""
        ...


class AssistantQueue(Protocol):
    """Очередь запросов к ассистенту."""

    async def enqueue(self) -> AssistantLease:
        """Ставит запрос в очередь или бросает QueueFullError."""
        ...
