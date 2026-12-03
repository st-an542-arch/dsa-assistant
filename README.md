# DSA Assistant

Backend MVP ассистента для подготовки к алгоритмическим собеседованиям: пользователи и
аутентификация, диалоги, сообщения, потоковые ответы ассистента (SSE), PostgreSQL и миграции.

Текущий статус: backend MVP. Пароли хранятся как Argon2id-хэши, регистрация и вход
работают. По умолчанию ассистент отвечает детерминированной заглушкой (`stub`), при
`ASSISTANT_BACKEND=local` включается локальная Qwen2.5-Coder + LoRA. Веб-интерфейс
находится в `public/`.

## Стек

- Python 3.12, FastAPI, Pydantic Settings, Uvicorn
- SQLAlchemy 2 (async) + asyncpg, Alembic
- PostgreSQL 16
- Argon2id (`argon2-cffi`) для хэширования паролей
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

Имена SSE-событий заданы enum `SseEvent` (`interfaces/api/sse.py`), коды
ошибок — `ErrorCode`. Фронтенд хранит маршруты, события и лимиты в
`public/site/js/contracts.js`; тест `tests/interfaces/api/test_frontend_contracts.py`
сверяет их с OpenAPI и доменными константами, чтобы имена не расходились.

## Публичный запуск в Docker Desktop (Windows)

1. Запустите Docker Desktop в режиме Linux-контейнеров. Для генерации на GPU
   проверьте, что Docker Desktop использует WSL 2 и видит NVIDIA GPU.
2. В Cloudflare Zero Trust настройте маршрут `dsaassistant.ru` → `HTTP` → `web:80`.
   Если маршрут уже работает, повторно создавать его не нужно.
3. В корне репозитория создайте локальный `.env.production` (или оставьте действующий):
   ```dotenv
   SITE_DOMAIN=dsaassistant.ru
   ACME_EMAIL=admin@example.com
   POSTGRES_PASSWORD=
   JWT_SECRET=
   CLOUDFLARE_TUNNEL_TOKEN=
   AUTH_COOKIE_SECURE=true
   ```
   Укажите свою почту, стойкий URL-безопасный пароль PostgreSQL, случайный JWT-секрет
   и токен коннектора Cloudflare. Для существующей БД пароль и JWT-секрет не меняйте
   при обычном обновлении. `ACME_EMAIL` обязателен для проверки конфигурации Compose,
   хотя Caddy в режиме туннеля не запускается. Файл хранится в репозитории вместе
   с рабочими значениями — так проект запускается на новом компьютере без настройки.
   Токен Cloudflare, пароль БД и JWT-секрет считаются скомпрометированными для всех,
   у кого есть доступ к репозиторию; при утечке перевыпустите токен туннеля.
4. Подготовленный снимок модели разместите в `models/qwen/` в корне репозитория:
   там должны лежать `model.safetensors`, `config.json`, файлы токенизатора и шаблон чата.
   Веса не входят в Git: на новом компьютере скопируйте готовую папку с рабочего хоста.
   Модель загружается с диска, токен Hugging Face для неё не нужен.
5. В PowerShell из корня репозитория выполните:

   ```powershell
   docker compose -f compose.desktop.yml -f deploy/compose.model.yml up -d --build --wait --wait-timeout 900
   ```

   Для **обновления уже запущенного сайта** пересоберите и пересоздайте только `app`:

   ```powershell
   docker compose -f compose.desktop.yml -f deploy/compose.model.yml build app
   docker compose -f compose.desktop.yml -f deploy/compose.model.yml up -d --no-deps --no-build --wait --wait-timeout 180 app
   ```

После первого запуска управляйте проектом в **Docker Desktop → Containers → dsa-assistant-site**.
Не запускайте второй публичный проект с тем же туннелем и отдельной БД. Проверьте
[готовность сайта](https://dsaassistant.ru/ready), затем отправьте вопрос в чате:
`/ready` проверяет только PostgreSQL, а не генерацию. Логи модели — в `app`, логи туннеля —
в `cloudflared`. [Инструкции по настройке туннеля и откату](deploy/README.md).

### Локальный запуск без туннеля

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-local.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-local.ps1 -Stop
```

Скрипт выбирает свободный порт на `127.0.0.1` и запускает отдельный проект
`dsa-assistant-local` с заглушкой. `-Stop` сохраняет данные локальной БД.

## Запуск только API без Docker

Требования: Python 3.12, [uv](https://docs.astral.sh/uv/), PostgreSQL 16.
Создайте локальный `.env` с `DATABASE_URL` для вашей БД и случайным `JWT_SECRET`.

```bash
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

### Публикация по HTTPS с доменом

Публичный запуск подготовлен в `docker-compose.prod.yml` и `deploy/`: Caddy на портах
80/443 сам получает и продлевает сертификат Let's Encrypt, сайт и API работают на одном
домене, HTTP перенаправляется на HTTPS, cookie сессии получает флаг `Secure`. Наружу
публикуется только `edge`, а `app` и `db` доступны лишь внутри сети Compose.

```powershell
# Создайте .env.production с SITE_DOMAIN, ACME_EMAIL, POSTGRES_PASSWORD и JWT_SECRET.
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
```

До первого запуска A/AAAA-запись домена должна указывать на сервер, а входящие порты
80/443 — быть открыты. Пошаговая инструкция, проверка сертификата, смена домена и
локальная проверка HTTPS — в [`deploy/README.md`](deploy/README.md).

Если провайдер или сеть не пропускают входящие 80/443, используйте Cloudflare Tunnel:
`docker-compose.prod.yml` + `deploy/compose.tunnel.yml`. Порты наружу не открываются,
TLS завершается в Cloudflare; порядок настройки — в том же
[`deploy/README.md`](deploy/README.md#если-входящие-80443-недоступны-cloudflare-tunnel).

## Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/dsa_assistant` | Подключение к PostgreSQL |
| `JWT_SECRET` | `dev-secret-change-me-in-production-32` | Секрет подписи JWT. **Обязательно замените в проде** |
| `JWT_ALGORITHM` | `HS256` | Алгоритм JWT |
| `ACCESS_TOKEN_TTL_MINUTES` | `30` | Время жизни access-токена и cookie |
| `AUTH_COOKIE_NAME` | `access_token` | Имя HttpOnly-cookie сессии |
| `AUTH_COOKIE_SECURE` | `false` | Флаг `Secure`; включайте при работе по HTTPS |
| `API_PREFIX` | `/api` | Префикс API-роутов |
| `CORS_ORIGINS` | `[]` | JSON-массив разрешённых origin'ов |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `text` | `text` локально, `json` в Docker/проде |
| `ASSISTANT_BACKEND` | `stub` | `stub` — заглушка, `local` — Qwen2.5-Coder + LoRA, `off`/`none` — отключён |
| `ASSISTANT_MAX_CONCURRENT` | `1` | Параллельные генерации |
| `ASSISTANT_QUEUE_LIMIT` | `100` | Размер in-process очереди |
| `ASSISTANT_QUEUE_TIMEOUT_SECONDS` | `60` | Ожидание слота в очереди |
| `ASSISTANT_STUB_ANSWER` | текст заглушки | Ответ stub-ассистента |
| `ASSISTANT_STUB_CHUNK_DELAY_SECONDS` | `0` | Задержка между чанками заглушки |
| `ASSISTANT_HF_TOKEN` | — | Токен Hugging Face для локальной модели (иначе `HF_TOKEN`) |
| `ASSISTANT_MAX_NEW_TOKENS` | `512` | Максимум новых токенов на ответ локальной модели |
| `ASSISTANT_TEMPERATURE` | `0.6` | Температура генерации локальной модели |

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
| `POST` | `/api/auth/logout` | Выход: удаляет HttpOnly-cookie сессии |
| `GET` | `/api/users/me` | Профиль текущего пользователя |
| `PATCH` | `/api/users/me` | Изменение отображаемого имени |
| `POST` | `/api/users/me/password` | Смена пароля |
| `GET` | `/api/chats` | Список диалогов |
| `POST` | `/api/chats` | Создание диалога |
| `GET` | `/api/chats/{chat_id}` | Диалог |
| `PATCH` | `/api/chats/{chat_id}` | Переименование диалога |
| `DELETE` | `/api/chats/{chat_id}` | Удаление диалога |
| `GET` | `/api/chats/trash` | Корзина удалённых диалогов |
| `POST` | `/api/chats/{chat_id}/restore` | Восстановление диалога из корзины |
| `GET` | `/api/chats/{chat_id}/messages` | Сообщения диалога (`limit`, `offset`) |
| `POST` | `/api/chats/{chat_id}/messages/stream` | Ответ ассистента потоком SSE |

Удаление в интерфейсе выполняется сразу, без окна подтверждения: диалог попадает
в корзину, доступную кнопкой в правом нижнем углу. Корзина хранит все удалённые
диалоги, любой из них можно вернуть вместе с перепиской. Диалог хранится в корзине
24 часа: после этого он удаляется окончательно (фоновая проверка раз в час, а также
при открытии корзины). Восстановление диалога, которого нет в корзине, возвращает
`404 not_found`.

После входа и регистрации сервер выставляет HttpOnly-cookie `access_token`
(`SameSite=Lax`, `Max-Age` равен TTL токена). Браузерный интерфейс полагается на
cookie, поэтому перезагрузка страницы не завершает сессию. API-клиенты могут
передавать токен в заголовке `Authorization: Bearer …` как раньше.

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

## Скорость потокового вывода

Скорость печати задаётся на клиенте в `public/site/js/config.js` и теперь
динамическая: `OUTPUT.CHARS_PER_SECOND = 40` — базовая скорость (25 мс на символ),
`OUTPUT.DYNAMIC_SPEED = true` включает адаптацию, `OUTPUT.MAX_CHARS_PER_SECOND = 250`
ограничивает ускорение (4 мс на символ). Чем больше текст отстаёт от сети, тем
короче интервал; при опустевшей очереди скорость плавно возвращается к базовой.
При сильном отставании (> 80 символов) вывод идёт пачками.

Серверная пауза между чанками заглушки — `ASSISTANT_STUB_CHUNK_DELAY_SECONDS`
(по умолчанию `0`, 1 чанк = 32 символа); она управляет поступлением данных,
а не скоростью печати.

## Локальная модель (Qwen2.5-Coder + LoRA)

`ASSISTANT_BACKEND=local` заменяет заглушку локальной моделью:
`Qwen/Qwen2.5-Coder-1.5B-Instruct` + LoRA-адаптер `Pavel8k61/qwen-coder-team`.

Тяжёлые зависимости вынесены в extra и по умолчанию не устанавливаются:

```bash
uv sync --extra local-model
```

Для запуска нужен доступ к базовой модели и адаптеру на Hugging Face. Если репозиторий
закрытый, задайте токен через `ASSISTANT_HF_TOKEN` или `HF_TOKEN`:

```bash
ASSISTANT_BACKEND=local uv run uvicorn dsa_assistant.interfaces.api.app:app --reload --no-access-log
```

Параметры генерации: `ASSISTANT_MAX_NEW_TOKENS` (512) и `ASSISTANT_TEMPERATURE` (0.6).
Модель загружается при старте приложения, поэтому первый запуск дольше обычного:
веса скачиваются с Hugging Face и кешируются в `~/.cache/huggingface`. Нужно порядка
4 ГБ RAM при работе на CPU (float32); на GPU используется float16 и заметно меньше
памяти. Если `ASSISTANT_BACKEND=local`, а ML-зависимости не установлены, приложение
завершится с `ModuleNotFoundError` при создании ассистента.

Docker-образ по умолчанию собирается без ML-зависимостей. Для локальной модели:

```bash
docker build --build-arg INSTALL_LOCAL_MODEL=1 -t dsa-assistant:local .
```

и передайте в окружение `ASSISTANT_BACKEND=local` и `ASSISTANT_HF_TOKEN`. Без
`INSTALL_LOCAL_MODEL=1` образ остаётся компактным и работает только со `stub`.

## Хранение паролей

Пароли хэшируются Argon2id (`infra/security/passwords.py`) со случайной солью
на каждый пароль. В `users.password_hash` хранится только строка вида
`$argon2id$v=19$m=65536,t=3,p=4$…`, открытый пароль не сохраняется и не пишется
в логи. Хэширование и проверка выполняются в рабочем потоке, чтобы не блокировать
цикл событий; одновременно считается не более двух хэшей (около 128 МиБ пиковой
памяти). Параметры подобраны для контейнера с 512 МиБ и выше.

По ответу вход не различает «нет пользователя» и «неверный пароль»: оба случая
дают `401 authentication_failed`. Ограничения частоты попыток входа
в MVP нет — перед публичным запуском его нужно добавить на прокси или в API.

## Проверки

```bash
uv run ruff check src tests alembic
uv run ruff format --check src tests alembic
uv run mypy
uv run pytest -m "not integration"
```

Фронтенд-тесты потокового вывода и контрактов:

```bash
cd public
npm ci
npm test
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

- Ассистент по умолчанию — детерминированная заглушка; локальная Qwen2.5-Coder +
  LoRA включается `ASSISTANT_BACKEND=local` и требует отдельной установки ML-зависимостей.
- Очередь ассистента in-process, без Redis и распределённых воркеров.
- Нет rate limiting, refresh-токенов, logout, удаления пользователя и cursor-пагинации.
- Веб-интерфейс находится в `public/`; для разработки он поднимается
  `public/deploy/compose.frontend.yml`, для публичного запуска по HTTPS —
  `docker-compose.prod.yml` (см. `deploy/README.md`).
- Одна реплика приложения: миграции выполняются при старте.
