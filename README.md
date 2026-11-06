# DSA Assistant

Backend MVP ассистента для подготовки к алгоритмическим собеседованиям: пользователи и
аутентификация, диалоги, сообщения, потоковые ответы ассистента (SSE), PostgreSQL и миграции.

Текущий статус: backend MVP. Реальный password hashing (argon2), настоящая LLM и фронтенд
подключаются отдельными владельцами. До этого регистрация и вход возвращают `503`, а ассистент
работает в режиме детерминированной заглушки (`stub`).

## Стек

- Python 3.12, FastAPI, Pydantic Settings, Uvicorn
- SQLAlchemy 2 (async) + asyncpg, Alembic
- PostgreSQL 16
- uv для зависимостей, Ruff, mypy, pytest
- Docker и Docker Compose
- GitHub Actions

Слои приложения:

```text
src/dsa_assistant/
├── domain/        # сущности, value objects, интерфейсы репозиториев
├── application/   # use case'ы, DTO, порты
├── infra/         # БД, безопасность, ассистент, логирование
└── interfaces/    # FastAPI: роутеры, схемы, middleware, контейнер зависимостей
```

## Быстрый старт локально

Требования: Python 3.12, [uv](https://docs.astral.sh/uv/), PostgreSQL 16.

```bash
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn dsa_assistant.interfaces.api.app:app --reload --no-access-log
```

Приложение будет доступно на `http://localhost:8000`, документация — на
`http://localhost:8000/docs`.

`--no-access-log` отключает access-log Uvicorn: приложение пишет собственный access-log
через middleware, без дублей.

## Запуск через Docker Compose

Задайте `JWT_SECRET` (compose не использует небезопасный дефолт):

```bash
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose up --build
```

На Windows PowerShell:

```powershell
$bytes = New-Object byte[] 48
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$env:JWT_SECRET = [Convert]::ToBase64String($bytes)
docker compose up --build
```

Что происходит при старте:

- поднимается `postgres:16-alpine` с volume `pgdata`;
- `app` ждёт healthcheck БД и выполняет `alembic upgrade head`;
- затем запускается Uvicorn с `--no-access-log`;
- `LOG_FORMAT=json` включает JSON-логи.

Адреса: `http://localhost:8000/docs`, `http://localhost:8000/health`,
`http://localhost:8000/ready`.

Миграции в compose выполняются при старте приложения. Это рассчитано на MVP с одной
репликой; при нескольких репликах миграции нужно выносить в отдельный job.

Данные БД сохраняются в volume `pgdata` и переживают рестарт контейнеров.

## Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant` | Подключение к PostgreSQL |
| `JWT_SECRET` | `dev-secret-change-me-in-production-32` | Секрет подписи JWT. **Обязательно замените в проде** |
| `JWT_ALGORITHM` | `HS256` | Алгоритм JWT |
| `ACCESS_TOKEN_TTL_MINUTES` | `30` | Время жизни access-токена |
| `API_PREFIX` | `/api` | Префикс API-роутов |
| `CORS_ORIGINS` | `[]` | JSON-массив разрешённых origin'ов |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `text` | `text` локально, `json` в Docker/проде |
| `ASSISTANT_BACKEND` | `stub` | `stub` — заглушка, `none` — ассистент отключён |
| `ASSISTANT_MAX_CONCURRENT` | `1` | Параллельные генерации |
| `ASSISTANT_QUEUE_LIMIT` | `100` | Размер in-process очереди |
| `ASSISTANT_QUEUE_TIMEOUT_SECONDS` | `60` | Ожидание слота в очереди |
| `ASSISTANT_STUB_ANSWER` | текст заглушки | Ответ stub-ассистента |
| `ASSISTANT_STUB_CHUNK_DELAY_SECONDS` | `0` | Задержка между чанками заглушки |

`TEST_DATABASE_URL` используется только integration-тестами и не должен совпадать с
`DATABASE_URL`.

## API

Все ответы содержат заголовок `X-Request-ID`. Входящий `X-Request-ID` принимается, если он
соответствует `[A-Za-z0-9._-]{1,64}`; иначе генерируется новый.

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/health` | Liveness, без зависимостей |
| `GET` | `/ready` | Readiness: `SELECT 1` в БД, `200` или `503` |
| `POST` | `/api/auth/register` | Регистрация |
| `POST` | `/api/auth/login` | Вход |
| `GET` | `/api/users/me` | Профиль текущего пользователя |
| `PATCH` | `/api/users/me` | Изменение отображаемого имени |
| `POST` | `/api/users/me/password` | Смена пароля |
| `GET` | `/api/chats` | Список диалогов |
| `POST` | `/api/chats` | Создание диалога |
| `GET` | `/api/chats/{chat_id}` | Диалог |
| `PATCH` | `/api/chats/{chat_id}` | Переименование диалога |
| `DELETE` | `/api/chats/{chat_id}` | Удаление диалога |
| `GET` | `/api/chats/{chat_id}/messages` | Сообщения диалога (`limit`, `offset`) |
| `POST` | `/api/chats/{chat_id}/messages/stream` | Ответ ассистента потоком SSE |

SSE-события:

| Событие | Данные |
|---|---|
| `queued` | `{"position": N}` |
| `queue_position` | `{"position": N}` |
| `generation_started` | `{}` |
| `delta` | `{"text": "..."}` |
| `completed` | `{"user_message": {...}, "assistant_message": {...}}` |
| `failed` | `{"code": "...", "message": "..."}` |

Подробные схемы запросов и ответов — в Swagger UI `/docs` и OpenAPI `/openapi.json`.

## Проверки

```bash
uv run ruff check src tests alembic
uv run ruff format --check src tests alembic
uv run mypy
uv run pytest -m "not integration"
```

Integration-тесты требуют отдельную БД:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant_test \
  uv run pytest -m integration
```

CI (`.github/workflows/ci.yml`) выполняет три job'а:

- `quality` — lint, format, mypy, unit/API-тесты;
- `integration` — миграции, `alembic check` и integration-тесты на PostgreSQL;
- `docker` — сборка образа без публикации.

## Логирование

- Логи приложения создаются через `dsa_assistant.infra.logging.get_logger`.
- `LOG_FORMAT=text` — человекочитаемый формат для локальной разработки.
- `LOG_FORMAT=json` — JSON-строка с `timestamp`, `level`, `logger`, `message`,
  `request_id`, `exception` и полями access-log.
- Access-log пишется middleware один раз на запрос: `event=http_request`, `method`,
  `path`, `status_code`, `duration_ms`, `request_id`.

## Известные ограничения MVP

- Password hashing не реализован: `/api/auth/*` возвращают `503` до подключения argon2.
- Ассистент — детерминированная заглушка, реальная LLM не подключена.
- Очередь ассистента in-process, без Redis и распределённых воркеров.
- Нет rate limiting, refresh-токенов, logout, удаления пользователя и cursor-пагинации.
- Фронтенд не входит в этот репозиторий.
- Одна реплика приложения: миграции выполняются при старте.
