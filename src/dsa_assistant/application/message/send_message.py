"""Сценарий отправки сообщения с потоковым ответом ассистента."""

import logging
from collections.abc import AsyncGenerator
from typing import Any

from dsa_assistant.application.chat.access import get_owned_chat
from dsa_assistant.application.common.errors import (
    AssistantUnavailableError,
    ErrorCode,
    QueueFullError,
    QueueTimeoutError,
    error_code,
)
from dsa_assistant.application.common.uow import UnitOfWorkFactory
from dsa_assistant.application.message.dto import (
    MessageCompleted,
    MessageDelta,
    MessageFailed,
    MessageGenerationStarted,
    MessageQueued,
    MessageQueuePositionChanged,
    MessageView,
    SendMessageCommand,
    SendMessageEvent,
)
from dsa_assistant.application.message.ports import (
    AssistantGateway,
    AssistantQueue,
    AssistantTurn,
)
from dsa_assistant.application.message.prompts import HISTORY_LIMIT, SYSTEM_PROMPT
from dsa_assistant.domain.common.errors import NotFoundError, ValidationError
from dsa_assistant.domain.common.time import utc_now
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.domain.message.value_objects import MessageContent

_EMPTY_ANSWER_MESSAGE = "Ассистент не вернул ответ"
_UNAVAILABLE_MESSAGE = "Ассистент временно недоступен"
_SAVE_FAILED_MESSAGE = "Не удалось сохранить сообщения"

_logger = logging.getLogger(__name__)


class SendMessage:
    """Отправляет сообщение ассистенту и транслирует ответ потоком."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        assistant: AssistantGateway,
        queue: AssistantQueue,
    ) -> None:
        self._uow_factory = uow_factory
        self._assistant = assistant
        self._queue = queue

    async def __call__(
        self,
        command: SendMessageCommand,
    ) -> AsyncGenerator[SendMessageEvent, None]:
        """Возвращает события очереди, генерации и сохранения сообщений."""
        try:
            content = MessageContent(command.content)
        except ValidationError as exc:
            yield MessageFailed(code=error_code(exc), message=str(exc))
            return

        requested_at = utc_now()

        try:
            turns = await self._build_turns(command, content)
        except NotFoundError as exc:
            yield MessageFailed(code=error_code(exc), message=str(exc))
            return

        try:
            lease = await self._queue.enqueue()
        except QueueFullError as exc:
            yield MessageFailed(code=exc.code, message=str(exc))
            return

        parts: list[str] = []
        metadata: dict[str, Any] = {}

        try:
            try:
                queued = False
                async for update in lease.updates():
                    if update.acquired:
                        yield MessageGenerationStarted()
                        break
                    if queued:
                        yield MessageQueuePositionChanged(position=update.position)
                    else:
                        yield MessageQueued(position=update.position)
                        queued = True
                else:
                    await lease.release()
                    yield MessageFailed(
                        code=ErrorCode.ASSISTANT_UNAVAILABLE,
                        message=_UNAVAILABLE_MESSAGE,
                    )
                    return
            except QueueTimeoutError as exc:
                await lease.release()
                yield MessageFailed(code=exc.code, message=str(exc))
                return

            try:
                async for chunk in self._assistant.stream(turns):
                    if chunk.text:
                        parts.append(chunk.text)
                        yield MessageDelta(text=chunk.text)
                    if chunk.metadata:
                        metadata.update(chunk.metadata)
            except Exception:
                _logger.exception("Assistant generation failed")
                error = AssistantUnavailableError(_UNAVAILABLE_MESSAGE)
                await lease.release()
                yield MessageFailed(code=error.code, message=str(error))
                return
        finally:
            await lease.release()

        answer = "".join(parts)
        if not answer.strip():
            yield MessageFailed(
                code=ErrorCode.ASSISTANT_UNAVAILABLE,
                message=_EMPTY_ANSWER_MESSAGE,
            )
            return

        completed_at = utc_now()
        try:
            async with self._uow_factory() as uow:
                chat = await get_owned_chat(uow.chats, command.actor_id, command.chat_id)
                user_message = await uow.messages.add(
                    Message.create(
                        chat_id=command.chat_id,
                        role=MessageRole.USER,
                        content=content,
                        created_at=requested_at,
                    )
                )
                assistant_message = await uow.messages.add(
                    Message.create(
                        chat_id=command.chat_id,
                        role=MessageRole.ASSISTANT,
                        content=MessageContent(answer),
                        metadata=metadata,
                        created_at=completed_at,
                    )
                )
                chat.touch(now=completed_at)
                await uow.chats.save(chat)
                await uow.commit()
        except NotFoundError as exc:
            yield MessageFailed(code=error_code(exc), message=str(exc))
            return
        except Exception:
            yield MessageFailed(
                code=ErrorCode.INTERNAL_ERROR,
                message=_SAVE_FAILED_MESSAGE,
            )
            return

        yield MessageCompleted(
            user_message=MessageView.from_message(user_message),
            assistant_message=MessageView.from_message(assistant_message),
        )

    async def _build_turns(
        self,
        command: SendMessageCommand,
        content: MessageContent,
    ) -> list[AssistantTurn]:
        """Загружает историю диалога и добавляет системную инструкцию и вопрос."""
        async with self._uow_factory() as uow:
            await get_owned_chat(uow.chats, command.actor_id, command.chat_id)
            history = await uow.messages.list_by_chat(command.chat_id)

        relevant = [
            message
            for message in history
            if message.role in (MessageRole.USER, MessageRole.ASSISTANT)
        ]
        turns = [AssistantTurn(role=MessageRole.SYSTEM, content=SYSTEM_PROMPT)]
        turns.extend(
            AssistantTurn(role=message.role, content=message.content.value)
            for message in relevant[-HISTORY_LIMIT:]
        )
        turns.append(AssistantTurn(role=MessageRole.USER, content=content.value))
        return turns
