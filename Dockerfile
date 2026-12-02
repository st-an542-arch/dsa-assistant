# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# Локальная модель (Qwen + LoRA) требует extra local-model:
#   docker build --build-arg INSTALL_LOCAL_MODEL=1 .
ARG INSTALL_LOCAL_MODEL=0

# Сначала зависимости: слой кэшируется, пока не изменились pyproject.toml и uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
RUN if [ "$INSTALL_LOCAL_MODEL" = "1" ]; then \
        uv sync --frozen --no-dev --extra local-model; \
    else \
        uv sync --frozen --no-dev; \
    fi

# Triton (Liger-ядра transformers) компилирует C-расширения во время генерации.
# Ставим после зависимостей, чтобы изменение этого слоя не сбрасывало кеш uv.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Non-root пользователь
RUN mkdir -p /app/.cache/huggingface \
    && useradd --create-home --uid 10001 app \
    && chown -R app:app /app
USER app

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000

CMD ["uvicorn", "dsa_assistant.interfaces.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
