"""Тесты детерминированной заглушки ассистента."""

import asyncio

import pytest

from dsa_assistant.application.message.ports import AssistantChunk, AssistantTurn
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.infra.assistant.stub import StubAssistantGateway

STOP_METADATA = {"model": "stub", "finish_reason": "stop"}


async def collect(
    gateway: StubAssistantGateway,
    turns: list[AssistantTurn] | None = None,
) -> list[AssistantChunk]:
    """Собирает чанки ответа заглушки."""
    return [chunk async for chunk in gateway.stream(turns or [])]


async def test_chunks_are_deterministic_and_metadata_is_final() -> None:
    """Ответ делится на чанки, последний чанк содержит metadata."""
    gateway = StubAssistantGateway("abcdefgh", chunk_size=3)

    chunks = await collect(gateway)

    assert [chunk.text for chunk in chunks] == ["abc", "def", "gh", ""]
    assert [chunk.metadata for chunk in chunks] == [{}, {}, {}, STOP_METADATA]


async def test_empty_answer_yields_only_metadata() -> None:
    """Пустой ответ не ломает поток: остаётся только служебный чанк."""
    gateway = StubAssistantGateway("")

    chunks = await collect(gateway)

    assert len(chunks) == 1
    assert chunks[0].text == ""
    assert chunks[0].metadata == STOP_METADATA


async def test_chunk_delay_is_applied() -> None:
    """Задержка применяется к каждому текстовому чанку."""
    gateway = StubAssistantGateway(
        "abcdef",
        chunk_size=3,
        chunk_delay_seconds=0.01,
    )
    loop = asyncio.get_running_loop()

    started = loop.time()
    chunks = await collect(gateway)
    elapsed = loop.time() - started

    assert [chunk.text for chunk in chunks] == ["abc", "def", ""]
    assert elapsed >= 0.015


async def test_last_user_question_can_be_included() -> None:
    """Опционально заглушка добавляет последний вопрос пользователя."""
    gateway = StubAssistantGateway("Ответ", include_question=True)
    turns = [
        AssistantTurn(role=MessageRole.SYSTEM, content="system"),
        AssistantTurn(role=MessageRole.USER, content="Первый вопрос"),
        AssistantTurn(role=MessageRole.ASSISTANT, content="Ответ"),
        AssistantTurn(role=MessageRole.USER, content="Последний вопрос"),
    ]

    chunks = await collect(gateway, turns)

    assert "".join(chunk.text for chunk in chunks) == "Ответ\n\nВопрос: Последний вопрос"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"chunk_size": 0},
        {"chunk_delay_seconds": -0.1},
    ],
)
def test_invalid_settings(kwargs: dict[str, float]) -> None:
    """Некорректные параметры заглушки отклоняются."""
    with pytest.raises(ValueError):
        StubAssistantGateway("Ответ", **kwargs)  # type: ignore[arg-type]
