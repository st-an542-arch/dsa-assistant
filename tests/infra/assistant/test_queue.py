"""Тесты in-process очереди запросов к ассистенту."""

import asyncio
from collections.abc import AsyncGenerator

import pytest

from dsa_assistant.application.common.errors import QueueFullError, QueueTimeoutError
from dsa_assistant.application.message.ports import QueueUpdate
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue

TIMEOUT = 1.0


async def first_update(updates: AsyncGenerator[QueueUpdate, None]) -> QueueUpdate:
    """Ждёт очередного обновления очереди с защитой от зависания."""
    return await asyncio.wait_for(anext(updates), TIMEOUT)


async def test_immediate_acquisition() -> None:
    """Свободный слот выдаётся сразу без позиции в очереди."""
    queue = AsyncioAssistantQueue()
    lease = await queue.enqueue()

    updates = lease.updates()
    assert await first_update(updates) == QueueUpdate(position=0, acquired=True)
    assert [update async for update in updates] == []

    await lease.release()


async def test_fifo_order_and_live_positions() -> None:
    """Запросы получают слот в порядке очереди, позиции обновляются."""
    queue = AsyncioAssistantQueue(max_concurrent=1)
    first = await queue.enqueue()
    second = await queue.enqueue()
    third = await queue.enqueue()

    second_updates = second.updates()
    third_updates = third.updates()

    assert await first_update(second_updates) == QueueUpdate(position=1, acquired=False)
    assert await first_update(third_updates) == QueueUpdate(position=2, acquired=False)

    await first.release()

    assert await first_update(second_updates) == QueueUpdate(position=0, acquired=True)
    assert await first_update(third_updates) == QueueUpdate(position=1, acquired=False)

    await second.release()

    assert await first_update(third_updates) == QueueUpdate(position=0, acquired=True)

    await third.release()
    await second_updates.aclose()
    await third_updates.aclose()


async def test_queue_full_when_limit_reached() -> None:
    """Очередь не принимает больше запросов, чем разрешено."""
    queue = AsyncioAssistantQueue(max_concurrent=1, queue_limit=1)
    first = await queue.enqueue()
    second = await queue.enqueue()

    with pytest.raises(QueueFullError):
        await queue.enqueue()

    await first.release()
    await second.release()


async def test_waiting_request_times_out() -> None:
    """Ожидание дольше таймаута завершается QueueTimeoutError."""
    queue = AsyncioAssistantQueue(max_concurrent=1, timeout_seconds=0.02)
    first = await queue.enqueue()
    second = await queue.enqueue()
    updates = second.updates()

    assert await first_update(updates) == QueueUpdate(position=1, acquired=False)
    with pytest.raises(QueueTimeoutError):
        await first_update(updates)

    await updates.aclose()
    await first.release()
    await second.release()

    new_lease = await queue.enqueue()
    new_updates = new_lease.updates()
    assert await first_update(new_updates) == QueueUpdate(position=0, acquired=True)
    await new_updates.aclose()
    await new_lease.release()


async def test_double_release_is_idempotent() -> None:
    """Повторный release не освобождает слот дважды."""
    queue = AsyncioAssistantQueue(max_concurrent=1)
    first = await queue.enqueue()

    await first.release()
    await first.release()

    second = await queue.enqueue()
    second_updates = second.updates()
    assert await first_update(second_updates) == QueueUpdate(position=0, acquired=True)
    await second_updates.aclose()
    await second.release()


async def test_release_waiting_request_shifts_positions() -> None:
    """Снятие ожидающего запроса сдвигает позиции остальных."""
    queue = AsyncioAssistantQueue(max_concurrent=1)
    first = await queue.enqueue()
    second = await queue.enqueue()
    third = await queue.enqueue()

    third_updates = third.updates()
    assert await first_update(third_updates) == QueueUpdate(position=2, acquired=False)

    await second.release()

    assert await first_update(third_updates) == QueueUpdate(position=1, acquired=False)

    await first.release()
    assert await first_update(third_updates) == QueueUpdate(position=0, acquired=True)

    await third.release()
    await third_updates.aclose()


async def test_cancelled_waiting_request_is_removed() -> None:
    """Отмена ожидания убирает запрос и сдвигает позиции."""
    queue = AsyncioAssistantQueue(max_concurrent=1)
    first = await queue.enqueue()
    second = await queue.enqueue()
    third = await queue.enqueue()

    second_updates = second.updates()
    third_updates = third.updates()
    assert await first_update(second_updates) == QueueUpdate(position=1, acquired=False)
    assert await first_update(third_updates) == QueueUpdate(position=2, acquired=False)

    pending = asyncio.create_task(anext(second_updates))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    assert await first_update(third_updates) == QueueUpdate(position=1, acquired=False)

    await first.release()
    assert await first_update(third_updates) == QueueUpdate(position=0, acquired=True)

    await third.release()
    await third_updates.aclose()


async def test_multiple_concurrent_slots() -> None:
    """При max_concurrent > 1 сразу выдаются несколько слотов."""
    queue = AsyncioAssistantQueue(max_concurrent=2)
    first = await queue.enqueue()
    second = await queue.enqueue()
    third = await queue.enqueue()

    first_updates = first.updates()
    second_updates = second.updates()
    assert await first_update(first_updates) == QueueUpdate(position=0, acquired=True)
    assert await first_update(second_updates) == QueueUpdate(position=0, acquired=True)

    third_updates = third.updates()
    assert await first_update(third_updates) == QueueUpdate(position=1, acquired=False)

    await first.release()
    assert await first_update(third_updates) == QueueUpdate(position=0, acquired=True)

    await second.release()
    await third.release()
    await first_updates.aclose()
    await second_updates.aclose()
    await third_updates.aclose()


async def test_repeated_acquire_and_release_does_not_leak_slots() -> None:
    """После освобождения слот снова доступен без утечек."""
    queue = AsyncioAssistantQueue(max_concurrent=1)

    for _ in range(5):
        lease = await queue.enqueue()
        updates = lease.updates()
        assert await first_update(updates) == QueueUpdate(position=0, acquired=True)
        await updates.aclose()
        await lease.release()


async def test_release_without_updates_removes_waiter() -> None:
    """release ожидающего lease без вызова updates снимает его с очереди."""
    queue = AsyncioAssistantQueue(max_concurrent=1)
    first = await queue.enqueue()
    second = await queue.enqueue()
    third = await queue.enqueue()

    await second.release()

    third_updates = third.updates()
    assert await first_update(third_updates) == QueueUpdate(position=1, acquired=False)

    await first.release()
    assert await first_update(third_updates) == QueueUpdate(position=0, acquired=True)

    await third.release()
    await third_updates.aclose()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_concurrent": 0},
        {"queue_limit": -1},
        {"timeout_seconds": 0},
    ],
)
def test_invalid_settings(kwargs: dict[str, int]) -> None:
    """Некорректные параметры очереди отклоняются."""
    with pytest.raises(ValueError):
        AsyncioAssistantQueue(**kwargs)  # type: ignore[arg-type]
