"""Асинхронная in-process очередь запросов к ассистенту."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from dsa_assistant.application.common.errors import QueueFullError, QueueTimeoutError
from dsa_assistant.application.message.ports import (
    AssistantLease,
    AssistantQueue,
    QueueUpdate,
)

_QUEUE_FULL_MESSAGE = "Очередь запросов к ассистенту переполнена"
_QUEUE_TIMEOUT_MESSAGE = "Истекло время ожидания свободного слота ассистента"


@dataclass(slots=True)
class _Waiter:
    """Ожидающий запрос с собственной позицией и событием пробуждения."""

    enqueued_at: float
    position: int
    granted: bool = False
    wake: asyncio.Event = field(default_factory=asyncio.Event)


class _AsyncioAssistantLease(AssistantLease):
    """Место запроса в очереди и его слот ассистента."""

    def __init__(
        self,
        queue: "AsyncioAssistantQueue",
        waiter: _Waiter | None,
        *,
        acquired: bool,
    ) -> None:
        self._queue = queue
        self._waiter = waiter
        self._immediate = acquired
        self._consumed = False
        self._released = False

    async def updates(self) -> AsyncIterator[QueueUpdate]:
        """Сообщает позицию в очереди и выдаёт слот ассистента."""
        if self._immediate:
            self._consumed = True
            yield QueueUpdate(position=0, acquired=True)
            return

        waiter = self._waiter
        if waiter is None:
            raise RuntimeError("У ожидающего lease нет состояния очереди")

        last_position: int | None = None
        try:
            while True:
                async with self._queue._lock:
                    if waiter.granted:
                        self._consumed = True
                        acquired_now = True
                        position = 0
                    else:
                        acquired_now = False
                        position = waiter.position
                        waiter.wake.clear()

                if acquired_now:
                    yield QueueUpdate(position=position, acquired=True)
                    return

                if position != last_position:
                    last_position = position
                    yield QueueUpdate(position=position, acquired=False)

                remaining = self._queue._remaining(waiter)
                if remaining <= 0:
                    if await self._queue._expire(waiter):
                        raise QueueTimeoutError(_QUEUE_TIMEOUT_MESSAGE)
                    continue

                try:
                    await asyncio.wait_for(waiter.wake.wait(), timeout=remaining)
                except TimeoutError:
                    continue
        finally:
            if not self._consumed:
                await self._queue._abandon(waiter)

    async def release(self) -> None:
        """Снимает запрос с ожидания или освобождает слот; идемпотентно."""
        await self._queue._release(self)


class AsyncioAssistantQueue(AssistantQueue):
    """FIFO-очередь с ограничением параллельных запросов и таймаутом ожидания."""

    def __init__(
        self,
        max_concurrent: int = 1,
        queue_limit: int = 100,
        timeout_seconds: float = 60.0,
    ) -> None:
        if max_concurrent < 1:
            raise ValueError("max_concurrent должен быть не меньше 1")
        if queue_limit < 0:
            raise ValueError("queue_limit не может быть отрицательным")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds должен быть положительным")

        self._max_concurrent = max_concurrent
        self._queue_limit = queue_limit
        self._timeout_seconds = timeout_seconds
        self._lock = asyncio.Lock()
        self._waiters: list[_Waiter] = []
        self._active = 0

    async def enqueue(self) -> AssistantLease:
        """Выдаёт свободный слот или ставит запрос в очередь."""
        async with self._lock:
            self._dispatch_locked()
            if self._active < self._max_concurrent and not self._waiters:
                self._active += 1
                return _AsyncioAssistantLease(self, None, acquired=True)

            if len(self._waiters) >= self._queue_limit:
                raise QueueFullError(_QUEUE_FULL_MESSAGE)

            waiter = _Waiter(
                enqueued_at=asyncio.get_running_loop().time(),
                position=len(self._waiters) + 1,
            )
            self._waiters.append(waiter)
            return _AsyncioAssistantLease(self, waiter, acquired=False)

    def _remaining(self, waiter: _Waiter) -> float:
        """Сколько секунд осталось ждать до таймаута."""
        deadline = waiter.enqueued_at + self._timeout_seconds
        return deadline - asyncio.get_running_loop().time()

    def _dispatch_locked(self) -> None:
        """Выдаёт свободные слоты первым ожидающим и обновляет позиции."""
        while self._active < self._max_concurrent and self._waiters:
            waiter = self._waiters.pop(0)
            waiter.granted = True
            self._active += 1
            waiter.wake.set()
        self._reindex_locked()

    def _reindex_locked(self) -> None:
        """Перенумеровывает ожидающих с 1 и будит тех, чья позиция изменилась."""
        for index, waiter in enumerate(self._waiters, start=1):
            if waiter.position != index:
                waiter.position = index
                waiter.wake.set()

    def _remove_locked(self, waiter: _Waiter) -> bool:
        """Убирает ожидающего из очереди; возвращает, был ли он в ней."""
        try:
            self._waiters.remove(waiter)
        except ValueError:
            return False
        self._reindex_locked()
        self._dispatch_locked()
        return True

    async def _expire(self, waiter: _Waiter) -> bool:
        """Помечает ожидание истёкшим; False, если слот уже выдан."""
        async with self._lock:
            if waiter.granted:
                return False
            self._remove_locked(waiter)
            return True

    async def _abandon(self, waiter: _Waiter) -> None:
        """Убирает ожидающего при отмене или закрытии генератора."""
        async with self._lock:
            if waiter.granted:
                return
            self._remove_locked(waiter)

    async def _release(self, lease: _AsyncioAssistantLease) -> None:
        """Освобождает слот или снимает ожидающего; повторный вызов безопасен."""
        async with self._lock:
            if lease._released:
                return
            lease._released = True

            if lease._immediate:
                self._active -= 1
                self._dispatch_locked()
                return

            waiter = lease._waiter
            if waiter is None:
                return
            if waiter.granted:
                self._active -= 1
                self._dispatch_locked()
            else:
                self._remove_locked(waiter)
