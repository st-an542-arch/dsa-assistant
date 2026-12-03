"""Verify that the local assistant actually streams a response on CUDA."""

import asyncio
import os

from dsa_assistant.application.message.ports import AssistantTurn
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.infra.assistant.stub import CodeGeneratorAssistantGateway


async def main() -> None:
    gateway = CodeGeneratorAssistantGateway(
        model_dir=os.environ["ASSISTANT_MODEL_DIR"], max_new_tokens=80
    )
    if gateway._model.device.type != "cuda":
        raise RuntimeError("Local model is not running on CUDA")
    turn = AssistantTurn(role=MessageRole.USER, content="Explain binary search and its complexity.")
    chunks = [chunk async for chunk in gateway.stream([turn])]
    text = "".join(chunk.text for chunk in chunks).strip()
    if not text or chunks[-1].metadata.get("model") != "local":
        raise RuntimeError("No local model response")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
