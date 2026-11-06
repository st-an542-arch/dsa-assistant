"""Фабрика ассистента по настройкам приложения."""

from dsa_assistant.application.message.ports import AssistantGateway, AssistantQueue
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue
from dsa_assistant.infra.assistant.stub import StubAssistantGateway
from dsa_assistant.settings import Settings


def build_assistant(
    settings: Settings,
) -> tuple[AssistantGateway, AssistantQueue] | None:
    """Собирает ассистента и очередь или возвращает None для отключённого backend."""
    backend = settings.assistant_backend.strip().lower()
    if backend != "stub":
        return None

    gateway = StubAssistantGateway(
        settings.assistant_stub_answer,
        chunk_delay_seconds=settings.assistant_stub_chunk_delay_seconds,
    )
    queue = AsyncioAssistantQueue(
        max_concurrent=settings.assistant_max_concurrent,
        queue_limit=settings.assistant_queue_limit,
        timeout_seconds=settings.assistant_queue_timeout_seconds,
    )
    return gateway, queue
