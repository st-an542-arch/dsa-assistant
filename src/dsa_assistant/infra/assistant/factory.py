"""Фабрика ассистента по настройкам приложения."""

from dsa_assistant.application.message.ports import AssistantGateway, AssistantQueue
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue
from dsa_assistant.infra.assistant.stub import (
    CodeGeneratorAssistantGateway,
    StubAssistantGateway,
)
from dsa_assistant.settings import Settings


def build_assistant(
    settings: Settings,
) -> tuple[AssistantGateway, AssistantQueue] | None:
    """Собирает ассистента и очередь или возвращает None для отключённого backend.

    Поддерживаемые backend: stub (заглушка), local (Qwen2.5-Coder + LoRA),
    off/none (ассистент отключён). Неизвестное значение также отключает ассистента.
    """
    backend = settings.assistant_backend.strip().lower()
    if backend in {"off", "none"}:
        return None

    gateway: AssistantGateway
    if backend == "local":
        gateway = CodeGeneratorAssistantGateway(
            hf_token=settings.assistant_hf_token,
            max_new_tokens=settings.assistant_max_new_tokens,
            temperature=settings.assistant_temperature,
            model_dir=settings.assistant_model_dir,
        )
    elif backend == "stub":
        gateway = StubAssistantGateway(
            settings.assistant_stub_answer,
            chunk_delay_seconds=settings.assistant_stub_chunk_delay_seconds,
        )
    else:
        return None

    queue = AsyncioAssistantQueue(
        max_concurrent=settings.assistant_max_concurrent,
        queue_limit=settings.assistant_queue_limit,
        timeout_seconds=settings.assistant_queue_timeout_seconds,
    )
    return gateway, queue
