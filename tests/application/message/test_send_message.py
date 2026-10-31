"""Unit-тесты сценария отправки сообщения и потокового ответа."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import timedelta

import pytest

from application.fakes import (
    BASE_TIME,
    FakeAssistantGateway,
    FakeAssistantQueue,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    queue_updates,
    seed_chat,
    seed_message,
)
from dsa_assistant.application.common.errors import ErrorCode, QueueFullError, QueueTimeoutError
from dsa_assistant.application.message.dto import (
    MessageCompleted,
    MessageDelta,
    MessageFailed,
    MessageGenerationStarted,
    MessageQueued,
    MessageQueuePositionChanged,
    SendMessageCommand,
    SendMessageEvent,
)
from dsa_assistant.application.message.ports import AssistantChunk, QueueUpdate
from dsa_assistant.application.message.prompts import HISTORY_LIMIT, SYSTEM_PROMPT
from dsa_assistant.application.message.send_message import SendMessage
from dsa_assistant.domain.common.ids import ChatId, UserId
from dsa_assistant.domain.message.enums import MessageRole

OWNER_ID = UserId(1)
CHAT_ID = ChatId(1)


async def collect(
    events: AsyncIterator[SendMessageEvent],
) -> list[SendMessageEvent]:
    """Собирает все события асинхронного генератора."""
    return [event async for event in events]


def make_command(content: str = "Как решить задачу?") -> SendMessageCommand:
    """Строит команду отправки сообщения владельцем диалога."""
    return SendMessageCommand(actor_id=OWNER_ID, chat_id=CHAT_ID, content=content)


def make_send(
    uow_factory: FakeUnitOfWorkFactory,
    chunks: Sequence[AssistantChunk],
    *,
    updates: Sequence[QueueUpdate] = (QueueUpdate(position=0, acquired=True),),
    updates_error: Exception | None = None,
    stall: bool = False,
    enqueue_error: Exception | None = None,
    error: Exception | None = None,
    after_first_chunk: Callable[[], Awaitable[None]] | None = None,
    stall_after_chunks: bool = False,
) -> tuple[SendMessage, FakeAssistantGateway, FakeAssistantQueue]:
    """Собирает сценарий с настраиваемыми ассистентом и очередью."""
    gateway = FakeAssistantGateway(
        chunks,
        error=error,
        after_first_chunk=after_first_chunk,
        stall_after_chunks=stall_after_chunks,
    )
    queue = FakeAssistantQueue(
        updates,
        updates_error=updates_error,
        stall=stall,
        enqueue_error=enqueue_error,
    )
    return SendMessage(uow_factory, gateway, queue), gateway, queue


async def test_send_message_happy_path(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Успешный ответ сохраняет пару сообщений и обновляет диалог."""
    seed_chat(store, OWNER_ID, created_at=BASE_TIME)
    seed_message(
        store,
        CHAT_ID,
        role=MessageRole.USER,
        content="Прошлый вопрос",
        created_at=BASE_TIME + timedelta(seconds=1),
    )
    seed_message(
        store,
        CHAT_ID,
        role=MessageRole.ASSISTANT,
        content="Прошлый ответ",
        created_at=BASE_TIME + timedelta(seconds=2),
    )
    use_case, gateway, queue = make_send(
        uow_factory,
        [
            AssistantChunk("При"),
            AssistantChunk("вет", {"model": "test"}),
        ],
        updates=queue_updates(2, 1),
    )

    events = await collect(use_case(make_command("Новый вопрос")))

    assert [type(event) for event in events] == [
        MessageQueued,
        MessageQueuePositionChanged,
        MessageGenerationStarted,
        MessageDelta,
        MessageDelta,
        MessageCompleted,
    ]
    assert events[0] == MessageQueued(position=2)
    assert events[1] == MessageQueuePositionChanged(position=1)
    assert events[3] == MessageDelta(text="При")
    assert events[4] == MessageDelta(text="вет")

    completed = events[-1]
    assert isinstance(completed, MessageCompleted)
    assert completed.user_message.role is MessageRole.USER
    assert completed.user_message.content == "Новый вопрос"
    assert completed.assistant_message.role is MessageRole.ASSISTANT
    assert completed.assistant_message.content == "Привет"
    assert completed.assistant_message.metadata == {"model": "test"}
    assert completed.user_message.created_at <= completed.assistant_message.created_at
    assert completed.user_message.chat_id == CHAT_ID

    stored_messages = uow_factory.store.messages
    assert len(stored_messages) == 4
    assert completed.user_message.id in stored_messages
    assert completed.assistant_message.id in stored_messages
    assert uow_factory.store.chats[CHAT_ID].updated_at == completed.assistant_message.created_at
    assert uow_factory.commit_count == 1
    assert queue.leases[0].released
    assert [turn.role for turn in gateway.received_turns[0]] == [
        MessageRole.SYSTEM,
        MessageRole.USER,
        MessageRole.ASSISTANT,
        MessageRole.USER,
    ]


async def test_send_message_starts_immediately_without_queue_events(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """При свободном слоте событие очереди не отправляется."""
    seed_chat(store, OWNER_ID)
    use_case, _, _ = make_send(uow_factory, [AssistantChunk("Ответ")])

    events = await collect(use_case(make_command()))

    assert isinstance(events[0], MessageGenerationStarted)
    assert not any(isinstance(event, MessageQueued) for event in events)
    assert isinstance(events[-1], MessageCompleted)


async def test_send_message_fails_when_queue_is_full(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Переполненная очередь завершает запрос ошибкой без записи."""
    seed_chat(store, OWNER_ID)
    use_case, gateway, queue = make_send(
        uow_factory,
        [AssistantChunk("Ответ")],
        enqueue_error=QueueFullError("Очередь переполнена"),
    )

    events = await collect(use_case(make_command()))

    assert events == [MessageFailed(code=ErrorCode.QUEUE_FULL, message="Очередь переполнена")]
    assert queue.leases == []
    assert gateway.received_turns == []
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0


async def test_send_message_fails_on_queue_timeout(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Таймаут ожидания освобождает lease и не пишет сообщения."""
    seed_chat(store, OWNER_ID)
    timeout = QueueTimeoutError("Истекло время ожидания")
    use_case, _, queue = make_send(
        uow_factory,
        [AssistantChunk("Ответ")],
        updates=[QueueUpdate(position=1, acquired=False)],
        updates_error=timeout,
    )

    events = await collect(use_case(make_command()))

    assert events == [
        MessageQueued(position=1),
        MessageFailed(code=ErrorCode.QUEUE_TIMEOUT, message="Истекло время ожидания"),
    ]
    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0


async def test_send_message_fails_when_assistant_errors_after_deltas(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Ошибка провайдера после части ответа не сохраняет ничего."""
    seed_chat(store, OWNER_ID)
    use_case, _, queue = make_send(
        uow_factory,
        [AssistantChunk("Часть")],
        error=RuntimeError("Провайдер недоступен"),
    )

    events = await collect(use_case(make_command()))

    assert [type(event) for event in events] == [
        MessageGenerationStarted,
        MessageDelta,
        MessageFailed,
    ]
    failed = events[-1]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.ASSISTANT_UNAVAILABLE
    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0


@pytest.mark.parametrize("chunks", [[], [AssistantChunk("   ")]])
async def test_send_message_fails_on_empty_answer(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    chunks: list[AssistantChunk],
) -> None:
    """Пустой или состоящий из пробелов ответ не сохраняется."""
    seed_chat(store, OWNER_ID)
    use_case, _, queue = make_send(uow_factory, chunks)

    events = await collect(use_case(make_command()))

    failed = events[-1]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.ASSISTANT_UNAVAILABLE
    assert not any(isinstance(event, MessageCompleted) for event in events)
    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0


async def test_send_message_cancellation_while_waiting_in_queue(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Отмена во время ожидания пробрасывается, но lease освобождается."""
    seed_chat(store, OWNER_ID)
    use_case, _, queue = make_send(
        uow_factory,
        [AssistantChunk("Ответ")],
        updates=[QueueUpdate(position=1, acquired=False)],
        stall=True,
    )
    generator = use_case(make_command())

    first = await anext(generator)
    assert first == MessageQueued(position=1)

    task = asyncio.create_task(anext(generator))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0
    await generator.aclose()


async def test_send_message_cancellation_while_streaming(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Отмена во время стрима пробрасывается, но lease освобождается."""
    seed_chat(store, OWNER_ID)
    use_case, _, queue = make_send(
        uow_factory,
        [AssistantChunk("Часть")],
        stall_after_chunks=True,
    )
    generator = use_case(make_command())

    assert isinstance(await anext(generator), MessageGenerationStarted)
    assert await anext(generator) == MessageDelta(text="Часть")

    task = asyncio.create_task(anext(generator))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0
    await generator.aclose()


async def test_send_message_fails_when_chat_deleted_during_stream(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Удалённый во время стрима диалог даёт NotFoundError без записи."""
    seed_chat(store, OWNER_ID)

    async def delete_chat() -> None:
        uow_factory.store.chats.pop(CHAT_ID, None)

    use_case, _, queue = make_send(
        uow_factory,
        [AssistantChunk("Часть")],
        after_first_chunk=delete_chat,
    )

    events = await collect(use_case(make_command()))

    assert [type(event) for event in events] == [
        MessageGenerationStarted,
        MessageDelta,
        MessageFailed,
    ]
    failed = events[-1]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.NOT_FOUND
    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 0


async def test_send_message_fails_when_commit_fails(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Ошибка commit даёт INTERNAL_ERROR и не публикует сообщения."""
    seed_chat(store, OWNER_ID, created_at=BASE_TIME)
    uow_factory.commit_error = RuntimeError("База недоступна")
    use_case, _, queue = make_send(uow_factory, [AssistantChunk("Ответ")])

    events = await collect(use_case(make_command()))

    failed = events[-1]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.INTERNAL_ERROR
    assert not any(isinstance(event, MessageCompleted) for event in events)
    assert queue.leases[0].released
    assert uow_factory.store.messages == {}
    assert uow_factory.store.chats[CHAT_ID].updated_at == BASE_TIME
    assert uow_factory.commit_count == 0


async def test_send_message_passes_limited_history_and_system_prompt(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """В историю ассистента попадают только последние реплики без SYSTEM из БД."""
    seed_chat(store, OWNER_ID)
    expected_history: list[str] = []
    for index in range(35):
        if index % 5 == 0:
            seed_message(
                store,
                CHAT_ID,
                role=MessageRole.SYSTEM,
                content=f"system-{index}",
                created_at=BASE_TIME + timedelta(seconds=index),
            )
            continue
        role = MessageRole.USER if index % 2 == 0 else MessageRole.ASSISTANT
        content = f"history-{index}"
        expected_history.append(content)
        seed_message(
            store,
            CHAT_ID,
            role=role,
            content=content,
            created_at=BASE_TIME + timedelta(seconds=index),
        )

    use_case, gateway, _ = make_send(uow_factory, [AssistantChunk("Ответ")])
    await collect(use_case(make_command("Новый вопрос")))

    turns = gateway.received_turns[0]
    assert turns[0].role is MessageRole.SYSTEM
    assert turns[0].content == SYSTEM_PROMPT
    assert len(turns) == HISTORY_LIMIT + 2
    assert [turn.content for turn in turns[1:-1]] == expected_history[-HISTORY_LIMIT:]
    assert all(turn.role in (MessageRole.USER, MessageRole.ASSISTANT) for turn in turns[1:])
    assert turns[-1].role is MessageRole.USER
    assert turns[-1].content == "Новый вопрос"


async def test_send_message_rejects_invalid_content(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Пустой текст сообщения даёт событие ValidationError без очереди и записи."""
    seed_chat(store, OWNER_ID)
    use_case, gateway, queue = make_send(uow_factory, [AssistantChunk("Ответ")])

    events = await collect(use_case(make_command("   ")))

    assert len(events) == 1
    failed = events[0]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.VALIDATION_ERROR
    assert queue.leases == []
    assert gateway.received_turns == []
    assert uow_factory.commit_count == 0


async def test_send_message_rejects_foreign_chat_before_queueing(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Чужой диалог даёт NotFoundError до постановки в очередь."""
    seed_chat(store, UserId(2))
    use_case, gateway, queue = make_send(uow_factory, [AssistantChunk("Ответ")])

    events = await collect(use_case(make_command()))

    assert len(events) == 1
    failed = events[0]
    assert isinstance(failed, MessageFailed)
    assert failed.code is ErrorCode.NOT_FOUND
    assert queue.leases == []
    assert gateway.received_turns == []
    assert uow_factory.commit_count == 0
