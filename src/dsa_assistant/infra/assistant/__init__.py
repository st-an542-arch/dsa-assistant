"""Ассистент: очередь запросов, заглушка, локальная модель и фабрика."""

from dsa_assistant.infra.assistant.factory import build_assistant
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue
from dsa_assistant.infra.assistant.stub import (
    CodeGeneratorAssistantGateway,
    LocalModelAssistantGateway,
    StubAssistantGateway,
)

__all__ = [
    "AsyncioAssistantQueue",
    "CodeGeneratorAssistantGateway",
    "LocalModelAssistantGateway",
    "StubAssistantGateway",
    "build_assistant",
]
