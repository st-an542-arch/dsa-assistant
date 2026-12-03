"""Локальная модель: подготовка диалога и выбор токена без загрузки весов."""

from typing import Any

from dsa_assistant.application.message.ports import AssistantTurn
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.infra.assistant.stub import (
    CodeGeneratorAssistantGateway,
    LocalModelAssistantGateway,
)


def test_to_messages_maps_roles() -> None:
    gateway = object.__new__(LocalModelAssistantGateway)

    messages = gateway._to_messages(
        [
            AssistantTurn(role=MessageRole.USER, content="Как решить Two Sum?"),
            AssistantTurn(role=MessageRole.ASSISTANT, content="Через хеш-таблицу."),
            AssistantTurn(role=MessageRole.SYSTEM, content="Будь краток."),
        ]
    )

    assert messages == [
        {"role": "system", "content": LocalModelAssistantGateway._SYSTEM_PROMPT},
        {"role": "user", "content": "Как решить Two Sum?"},
        {"role": "assistant", "content": "Через хеш-таблицу."},
        {"role": "system", "content": "Будь краток."},
    ]


def test_code_generator_uses_hf_token_fallback(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    def fake_init(self: Any, **kwargs: Any) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(LocalModelAssistantGateway, "__init__", fake_init)
    monkeypatch.setenv("HF_TOKEN", "hf_from_env")

    CodeGeneratorAssistantGateway()

    assert captured["hf_token"] == "hf_from_env"
    assert captured["model_name"] == "local"


def test_local_snapshot_does_not_use_remote_adapter_or_token(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    def fake_init(self: Any, **kwargs: Any) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(LocalModelAssistantGateway, "__init__", fake_init)
    monkeypatch.setenv("HF_TOKEN", "unused")

    CodeGeneratorAssistantGateway(model_dir="/models/qwen")

    assert captured["base_model"] == "/models/qwen"
    assert captured["lora_repo"] is None
    assert "hf_token" not in captured
