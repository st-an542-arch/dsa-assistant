"""Ассистенты: детерминированная заглушка и локальная модель."""

import asyncio
import threading
from collections.abc import AsyncIterator, Sequence

from dsa_assistant.application.message.ports import (
    AssistantChunk,
    AssistantGateway,
    AssistantTurn,
)
from dsa_assistant.domain.message.enums import MessageRole

_STUB_MODEL = "stub"
_DEFAULT_CHUNK_SIZE = 32

_LOCAL_MODEL = "local"

# Модель и LoRA-адаптеры из model_service.py
_CODEGEN_BASE_MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
_CODEGEN_LORA_REPO = "Pavel8k61/qwen-coder-team"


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


class LocalModelAssistantGateway(AssistantGateway):
    """Потоковый ассистент на локальной causal LM с LoRA-адаптерами."""

    _SYSTEM_PROMPT = (
        "You are an expert programming assistant proficient in multiple "
        "programming languages."
    )

    def __init__(
        self,
        base_model: str,
        lora_repo: str,
        hf_token: str | None = None,
        max_new_tokens: int = 512,
        temperature: float = 0.6,
        model_name: str = _LOCAL_MODEL,
    ) -> None:
        import torch
        from huggingface_hub import login
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if hf_token:
            login(hf_token)

        self._torch = torch
        self._model_name = model_name
        self._max_new_tokens = max_new_tokens
        self._temperature = temperature

        self._tokenizer = AutoTokenizer.from_pretrained(base_model, token=hf_token)
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        base = AutoModelForCausalLM.from_pretrained(
            base_model,
            dtype=dtype,
            device_map="auto",
            token=hf_token,
        )
        self._model = PeftModel.from_pretrained(base, lora_repo, token=hf_token)
        self._model.eval()

    async def stream(self, turns: Sequence[AssistantTurn]) -> AsyncIterator[AssistantChunk]:
        """Генерирует ответ в отдельном потоке и отдаёт токены чанками."""
        from transformers import TextIteratorStreamer

        messages = self._to_messages(turns)
        inputs = self._tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
        ).to(self._model.device)

        streamer = TextIteratorStreamer(
            self._tokenizer,
            skip_prompt=True,
            skip_special_tokens=True,
        )
        error: list[BaseException] = []

        def _generate() -> None:
            try:
                with self._torch.no_grad():
                    self._model.generate(
                        **inputs,
                        max_new_tokens=self._max_new_tokens,
                        temperature=self._temperature,
                        do_sample=True,
                        pad_token_id=self._tokenizer.eos_token_id,
                        streamer=streamer,
                    )
            except BaseException as exc:  # noqa: BLE001 — пробрасываем в event loop
                error.append(exc)
            finally:
                streamer.end()

        thread = threading.Thread(target=_generate, daemon=True)
        thread.start()

        sentinel = object()
        while True:
            token = await asyncio.to_thread(next, streamer, sentinel)
            if token is sentinel:
                break
            if token:
                yield AssistantChunk(text=token)

        thread.join()
        if error:
            raise error[0]

        yield AssistantChunk(
            text="",
            metadata={"model": self._model_name, "finish_reason": "stop"},
        )

    def _to_messages(self, turns: Sequence[AssistantTurn]) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": self._SYSTEM_PROMPT}]
        for turn in turns:
            role = (
                "assistant"
                if turn.role is MessageRole.ASSISTANT
                else "user"
                if turn.role is MessageRole.USER
                else "system"
            )
            messages.append({"role": role, "content": turn.content})
        return messages


import os  # убедитесь, что os импортирован вверху файла

class CodeGeneratorAssistantGateway(LocalModelAssistantGateway):
    """Порт модели из model_service.py: Qwen2.5-Coder-1.5B-Instruct + LoRA."""

    def __init__(
        self,
        hf_token: str | None = None,
        max_new_tokens: int = 512,
        temperature: float = 0.6,
    ) -> None:
        # Автоматически берем токен из .env или переменной окружения
        token = hf_token or os.getenv("HF_TOKEN")

        super().__init__(
            base_model=_CODEGEN_BASE_MODEL,
            lora_repo=_CODEGEN_LORA_REPO,
            hf_token=token,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            model_name=_LOCAL_MODEL,
        )

    def __init__(
        self,
        hf_token: str | None = None,
        max_new_tokens: int = 512,
        temperature: float = 0.6,
    ) -> None:
        super().__init__(
            base_model=_CODEGEN_BASE_MODEL,
            lora_repo=_CODEGEN_LORA_REPO,
            hf_token=hf_token,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            model_name=_LOCAL_MODEL,
        )
