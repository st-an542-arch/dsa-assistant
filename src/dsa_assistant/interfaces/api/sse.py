"""Сериализация событий в формат Server-Sent Events."""

import enum
import json
from collections.abc import AsyncGenerator, AsyncIterator

from dsa_assistant.application.message.dto import (
    MessageCompleted,
    MessageDelta,
    MessageFailed,
    MessageGenerationStarted,
    MessageQueued,
    MessageQueuePositionChanged,
    SendMessageEvent,
)
from dsa_assistant.interfaces.api.schemas import MessageResponse


class SseEvent(enum.StrEnum):
    """Имена событий Server-Sent Events; используются и в тестах контракта."""

    QUEUED = "queued"
    QUEUE_POSITION = "queue_position"
    GENERATION_STARTED = "generation_started"
    DELTA = "delta"
    COMPLETED = "completed"
    FAILED = "failed"


def _format(event: str, data: dict[str, object]) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


def serialize_event(event: SendMessageEvent) -> str:
    """Преобразует событие приложения в SSE-сообщение."""
    if isinstance(event, MessageQueued):
        return _format(SseEvent.QUEUED, {"position": event.position})
    if isinstance(event, MessageQueuePositionChanged):
        return _format(SseEvent.QUEUE_POSITION, {"position": event.position})
    if isinstance(event, MessageGenerationStarted):
        return _format(SseEvent.GENERATION_STARTED, {})
    if isinstance(event, MessageDelta):
        return _format(SseEvent.DELTA, {"text": event.text})
    if isinstance(event, MessageCompleted):
        return _format(
            SseEvent.COMPLETED,
            {
                "user_message": MessageResponse.from_view(event.user_message).model_dump(
                    mode="json"
                ),
                "assistant_message": MessageResponse.from_view(event.assistant_message).model_dump(
                    mode="json"
                ),
            },
        )
    if isinstance(event, MessageFailed):
        return _format(SseEvent.FAILED, {"code": event.code.value, "message": event.message})
    raise TypeError(f"Неизвестное событие: {type(event)!r}")


async def event_stream(
    events: AsyncGenerator[SendMessageEvent, None],
) -> AsyncIterator[str]:
    """Отдаёт SSE-строки и закрывает генератор при завершении или disconnect."""
    try:
        async for event in events:
            yield serialize_event(event)
            if isinstance(event, (MessageCompleted, MessageFailed)):
                return
    finally:
        await events.aclose()
