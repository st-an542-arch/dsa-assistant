"""Выбор ассистента по ASSISTANT_BACKEND."""

from typing import Any

from dsa_assistant.infra.assistant import factory
from dsa_assistant.infra.assistant.queue import AsyncioAssistantQueue
from dsa_assistant.infra.assistant.stub import StubAssistantGateway
from dsa_assistant.settings import Settings


def _settings(**overrides: Any) -> Settings:
    """Настройки без чтения .env: значения задаются явно."""
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


def test_stub_backend_returns_stub_and_queue() -> None:
    assistant = factory.build_assistant(_settings(assistant_backend="stub"))

    assert assistant is not None
    gateway, queue = assistant
    assert isinstance(gateway, StubAssistantGateway)
    assert isinstance(queue, AsyncioAssistantQueue)


def test_disabled_backends_return_none() -> None:
    for backend in ("off", "none", "unknown"):
        assert factory.build_assistant(_settings(assistant_backend=backend)) is None


def test_local_backend_passes_model_settings(monkeypatch: Any) -> None:
    captured: dict[str, Any] = {}

    class FakeCodeGenerator:
        def __init__(
            self,
            *,
            hf_token: str | None = None,
            max_new_tokens: int = 512,
            temperature: float = 0.6,
            model_dir: str | None = None,
        ) -> None:
            captured.update(
                hf_token=hf_token,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                model_dir=model_dir,
            )

    monkeypatch.setattr(factory, "CodeGeneratorAssistantGateway", FakeCodeGenerator)

    assistant = factory.build_assistant(
        _settings(
            assistant_backend="local",
            assistant_hf_token="hf_test",
            assistant_max_new_tokens=64,
            assistant_temperature=0.3,
            assistant_model_dir="/models/qwen",
        )
    )

    assert assistant is not None
    gateway, queue = assistant
    assert isinstance(gateway, FakeCodeGenerator)
    assert isinstance(queue, AsyncioAssistantQueue)
    assert captured == {
        "hf_token": "hf_test",
        "max_new_tokens": 64,
        "temperature": 0.3,
        "model_dir": "/models/qwen",
    }
