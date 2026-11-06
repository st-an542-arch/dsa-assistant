"""Unit-тесты сериализации и закрытия SSE-потока."""

from collections.abc import AsyncGenerator

from dsa_assistant.application.common.errors import ErrorCode
from dsa_assistant.application.message.dto import (
    MessageDelta,
    MessageFailed,
    MessageGenerationStarted,
    SendMessageEvent,
)
from dsa_assistant.interfaces.api.sse import event_stream


async def test_event_stream_closes_generator_on_disconnect() -> None:
    """При закрытии SSE-потока исходный генератор закрывается."""
    closed = False

    async def events() -> AsyncGenerator[SendMessageEvent, None]:
        nonlocal closed
        try:
            yield MessageGenerationStarted()
            yield MessageDelta(text="часть")
        finally:
            closed = True

    stream = event_stream(events())
    assert await anext(stream) == "event: generation_started\ndata: {}\n\n"

    await stream.aclose()

    assert closed


async def test_event_stream_stops_after_terminal_event() -> None:
    """После failed поток закрывается и не отдаёт следующие события."""
    closed = False

    async def events() -> AsyncGenerator[SendMessageEvent, None]:
        nonlocal closed
        try:
            yield MessageGenerationStarted()
            yield MessageFailed(
                code=ErrorCode.ASSISTANT_UNAVAILABLE,
                message="нет ответа",
            )
            yield MessageDelta(text="лишнее")
        finally:
            closed = True

    chunks = [chunk async for chunk in event_stream(events())]

    assert len(chunks) == 2
    assert chunks[0].startswith("event: generation_started")
    assert chunks[1].startswith("event: failed")
    assert closed
