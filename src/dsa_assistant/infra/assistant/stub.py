"""Детерминированная заглушка потокового ассистента."""

import asyncio
from collections.abc import AsyncIterator, Sequence

from dsa_assistant.application.message.ports import (
    AssistantChunk,
    AssistantGateway,
    AssistantTurn,
)
from dsa_assistant.domain.message.enums import MessageRole

_STUB_MODEL = "stub"
_DEFAULT_CHUNK_SIZE = 32


class StubAssistantGateway(AssistantGateway):
    """Возвращает заранее заданный ответ, разбитый на чанки."""

    def __init__(
        self,
        answer: str,
        chunk_size: int = _DEFAULT_CHUNK_SIZE,
        chunk_delay_seconds: float = 0.0,
        include_question: bool = False,
    ) -> None:
        if chunk_size < 1:
            raise ValueError("chunk_size должен быть не меньше 1")
        if chunk_delay_seconds < 0:
            raise ValueError("chunk_delay_seconds не может быть отрицательным")

        self._answer = answer
        self._chunk_size = chunk_size
        self._chunk_delay_seconds = chunk_delay_seconds
        self._include_question = include_question

    async def stream(self, turns: Sequence[AssistantTurn]) -> AsyncIterator[AssistantChunk]:
        """Отдаёт ответ чанками и завершает поток служебным чанком."""
        answer = self._build_answer(turns)
        for chunk in self._split(answer):
            if self._chunk_delay_seconds:
                await asyncio.sleep(self._chunk_delay_seconds)
            yield AssistantChunk(text=chunk)

        yield AssistantChunk(
            text="",
            metadata={"model": _STUB_MODEL, "finish_reason": "stop"},
        )

    def _build_answer(self, turns: Sequence[AssistantTurn]) -> str:
        if not self._include_question:
            return self._answer
        question = next(
            (turn.content for turn in reversed(turns) if turn.role is MessageRole.USER),
            "",
        )
        if not question:
            return self._answer
        if not self._answer:
            return question
        return f"{self._answer}\n\nВопрос: {question}"

    def _split(self, text: str) -> list[str]:
        if not text:
            return []
        return [
            text[start : start + self._chunk_size]
            for start in range(0, len(text), self._chunk_size)
        ]
