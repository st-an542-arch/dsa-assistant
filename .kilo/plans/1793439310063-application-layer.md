# План: application-слой `dsa-assistant`

## Контекст

- Домен и infra уже готовы: `User`, `Chat`, `Message`, порты репозиториев, SQLAlchemy-модели/репозитории/мапперы и миграция.
- `src/dsa_assistant/application` и `src/dsa_assistant/interfaces` пока пусты.
- Репозитории infra делают только `flush`; `commit`/`rollback` — ответственность application-слоя.
- В зависимостях нет хэширования паролей, JWT и LLM-клиента. Application-слой должен зависеть только от собственных портов, stdlib и домена.

## Зафиксированные решения

- Объём: регистрация/вход/профиль, CRUD чатов, список сообщений, отправка сообщения с потоковым ответом LLM.
- Аутентификация: только access JWT. Application выпускает и проверяет токен через порт `AccessTokenService`; регистрация сразу возвращает токен.
- Транзакции: `UnitOfWorkFactory`; каждый use case создаёт короткоживущий `UnitOfWork` на транзакцию.
- `SendMessage`: сначала чтение истории, затем очередь LLM, стрим, и только после успешного завершения — одна транзакция записи пары сообщений. При ошибке/отмене не сохраняется ничего.
- Очередь LLM: in-process, FIFO, live-позиция. Ориентир для будущего адаптера: одновременно 1 запрос, максимум 100 ожидающих, таймаут ожидания 60 секунд.
- Ошибки стрима: терминальное событие `MessageFailed`; непредвиденные программные ошибки пробрасываются.
- План ограничен `src/dsa_assistant/application` и тестами. Единственное изменение вне этих каталогов — dev-зависимость `pytest-asyncio` и настройка pytest.

## Границы

Входит:

- `src/dsa_assistant/application/**`
- `tests/application/**`
- `pyproject.toml`: `pytest-asyncio` в dev-группе и `asyncio_mode = "auto"`.

Не входит:

- FastAPI-роуты, Pydantic-схемы, SSE/WebSocket-транспорт.
- Реализации `UnitOfWork`, `PasswordHasher`, `AccessTokenService`, `AssistantGateway`, `AssistantQueue` в infra.
- JWT-библиотека, argon2/bcrypt, LLM-провайдер, asyncio-очередь.
- Миграции и изменения домена/infra.

## Структура пакета

```text
src/dsa_assistant/application/
├── __init__.py                 # docstring, без широкого реэкспорта
├── common/
│   ├── __init__.py
│   ├── errors.py               # ErrorCode, ApplicationError и подклассы
│   ├── security.py             # PasswordHasher, AccessTokenService
│   └── uow.py                  # UnitOfWork, UnitOfWorkFactory
├── user/
│   ├── __init__.py
│   ├── dto.py                  # UserProfile, AuthResult, команды/запросы
│   ├── value_objects.py        # PlainPassword
│   └── use_cases.py            # RegisterUser, LoginUser, GetProfile, UpdateProfile, ChangePassword
├── chat/
│   ├── __init__.py
│   ├── access.py               # get_owned_chat
│   ├── dto.py                  # ChatView, команды/запросы
│   └── use_cases.py            # CreateChat, ListChats, GetChat, RenameChat, DeleteChat
└── message/
    ├── __init__.py
    ├── dto.py                  # MessageView, события SendMessage, команды/запросы
    ├── ports.py                # AssistantTurn, AssistantChunk, AssistantGateway, AssistantQueue
    ├── prompts.py              # SYSTEM_PROMPT, HISTORY_LIMIT
    ├── list_messages.py        # ListMessages
    └── send_message.py         # SendMessage
```

`__init__.py` подпакетов реэкспортируют публичные DTO, use case'ы и порты. Верхнеуровневый `application/__init__.py` оставить docstring'ом, чтобы не разрастался импорт всего слоя.

## Порты и общие типы

### UnitOfWork

```python
# application/common/uow.py
class UnitOfWork(Protocol):
    @property
    def users(self) -> UserRepository: ...
    @property
    def chats(self) -> ChatRepository: ...
    @property
    def messages(self) -> MessageRepository: ...

    async def __aenter__(self) -> Self: ...
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None: ...

    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self) -> UnitOfWork: ...
```

Контракт реализации (позже в infra):

- каждый вызов фабрики создаёт новую сессию/транзакцию;
- репозитории внутри UoW используют одну сессию;
- `commit` фиксирует, `rollback` откатывает;
- `__aexit__` откатывает незакоммиченную транзакцию и закрывает сессию.

### Security

```python
# application/common/security.py
class PasswordHasher(Protocol):
    async def hash(self, password: str) -> PasswordHash: ...
    async def verify(self, password: str, password_hash: PasswordHash) -> bool: ...


class AccessTokenService(Protocol):
    def issue(self, user_id: UserId) -> str: ...
    def verify(self, token: str) -> UserId: ...
```

- `PasswordHasher` асинхронный, чтобы адаптер мог вынести CPU-работу в thread pool. `verify` возвращает `False` для пустого/некорректного пароля, а не бросает исключение.
- `AccessTokenService.verify` бросает `InvalidTokenError` при неверном/просроченном токене.
- JWT: только access, TTL задаётся адаптером (ориентир — 30 минут).
- Защищённые use case'ы не проверяют токен: `interfaces` вызывает `verify`, получает `UserId` и передаёт его как `actor_id`.

### Ошибки

```python
# application/common/errors.py
class ErrorCode(enum.StrEnum):
    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    PERMISSION_DENIED = "permission_denied"
    AUTHENTICATION_FAILED = "authentication_failed"
    INVALID_TOKEN = "invalid_token"
    QUEUE_FULL = "queue_full"
    QUEUE_TIMEOUT = "queue_timeout"
    ASSISTANT_UNAVAILABLE = "assistant_unavailable"
    INTERNAL_ERROR = "internal_error"


class ApplicationError(Exception):
    code: ErrorCode = ErrorCode.INTERNAL_ERROR


class AuthenticationError(ApplicationError):
    code = ErrorCode.AUTHENTICATION_FAILED


class InvalidTokenError(ApplicationError):
    code = ErrorCode.INVALID_TOKEN


class QueueFullError(ApplicationError):
    code = ErrorCode.QUEUE_FULL


class QueueTimeoutError(ApplicationError):
    code = ErrorCode.QUEUE_TIMEOUT


class AssistantUnavailableError(ApplicationError):
    code = ErrorCode.ASSISTANT_UNAVAILABLE


class InternalError(ApplicationError):
    code = ErrorCode.INTERNAL_ERROR


def error_code(exc: Exception) -> ErrorCode:
    """ApplicationError -> его code; доменные ошибки -> соответствующий ErrorCode."""
```

- Доменные `ValidationError`, `NotFoundError`, `ConflictError`, `PermissionDeniedError` не дублировать: использовать их в use case'ах.
- Для чужих и несуществующих чатов возвращать `NotFoundError("Диалог не найден")`, чтобы не раскрывать существование чужих ресурсов.

### Assistant

```python
# application/message/ports.py
@dataclass(frozen=True, slots=True)
class AssistantTurn:
    role: MessageRole
    content: str


@dataclass(frozen=True, slots=True)
class AssistantChunk:
    text: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


class AssistantGateway(Protocol):
    def stream(self, turns: Sequence[AssistantTurn]) -> AsyncIterator[AssistantChunk]: ...


@dataclass(frozen=True, slots=True)
class QueueUpdate:
    position: int
    acquired: bool


class AssistantLease(Protocol):
    def updates(self) -> AsyncIterator[QueueUpdate]: ...
    async def release(self) -> None: ...


class AssistantQueue(Protocol):
    async def enqueue(self) -> AssistantLease: ...
```

Контракт очереди:

- `enqueue` сразу ставит запрос в FIFO; при переполнении бросает `QueueFullError`.
- `updates()` сначала отдаёт текущую позицию (`acquired=False`, позиция 1-based), затем сообщает об изменениях; при получении слота отдаёт `QueueUpdate(position=0, acquired=True)` и завершается.
- Если ожидание превысило лимит, `updates()` бросает `QueueTimeoutError`.
- `release()` идемпотентен: снимает ожидающий запрос или освобождает слот.
- Адаптер (вне scope): одновременно 1 LLM-запрос, максимум 100 ожидающих, таймаут ожидания 60 секунд, live-обновление позиций.

## DTO и use case'ы

### User

```python
@dataclass(frozen=True, slots=True)
class UserProfile:
    id: UserId
    login: str
    user_name: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AuthResult:
    user: UserProfile
    access_token: str


@dataclass(frozen=True, slots=True)
class RegisterUserCommand:
    login: str
    user_name: str
    password: str


@dataclass(frozen=True, slots=True)
class LoginCommand:
    login: str
    password: str


@dataclass(frozen=True, slots=True)
class GetProfileQuery:
    actor_id: UserId


@dataclass(frozen=True, slots=True)
class UpdateProfileCommand:
    actor_id: UserId
    user_name: str


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    actor_id: UserId
    current_password: str
    new_password: str
```

`PlainPassword`:

- `PASSWORD_MIN_LENGTH = 8`, `PASSWORD_MAX_LENGTH = 128`.
- Непустой, не из одних пробелов, длина в пределах; иначе `ValidationError`.
- `value: str = field(repr=False)`, чтобы пароль не попадал в `repr`.
- Для входа политика не применяется: `LoginUser` передаёт сырой пароль в `PasswordHasher.verify`, чтобы неверный пароль давал `AuthenticationError`, а не `ValidationError`.

Use case'ы:

- `RegisterUser(uow_factory, password_hasher, token_service) -> AuthResult`
  - валидировать `Login`, `UserName`, `PlainPassword`;
  - проверить `exists_by_login`; при занятом логине — `ConflictError`;
  - захэшировать пароль;
  - добавить пользователя, выпустить токен (id уже назначен), затем `commit`;
  - вернуть профиль и токен.
- `LoginUser(uow_factory, password_hasher, token_service) -> AuthResult`
  - найти по логину; для отсутствующего пользователя и неверного пароля — одинаковая `AuthenticationError("Неверный логин или пароль")`;
  - проверку пароля выполнять после закрытия транзакции;
  - выпустить токен и вернуть `AuthResult`.
- `GetProfile(uow_factory) -> UserProfile`
  - `users.get(actor_id)`; нет пользователя — `NotFoundError`.
- `UpdateProfile(uow_factory) -> UserProfile`
  - валидировать `UserName`, загрузить, `user.rename`, `save`, `commit`.
- `ChangePassword(uow_factory, password_hasher) -> None`
  - загрузить пользователя, проверить текущий пароль вне транзакции;
  - неверный текущий пароль — `AuthenticationError`;
  - валидировать новый `PlainPassword`, захэшировать вне транзакции;
  - сохранить новый хэш и `commit`.

Все use case'ы принимают один frozen dataclass-команду/запрос и возвращают DTO, а не доменную сущность. `password_hash` никогда не попадает в DTO.

### Chat

```python
@dataclass(frozen=True, slots=True)
class ChatView:
    id: ChatId
    title: str
    created_at: datetime
    updated_at: datetime
```

Команды/запросы: `CreateChatCommand(actor_id, title: str | None = None)`, `ListChatsQuery(actor_id)`, `GetChatQuery(actor_id, chat_id)`, `RenameChatCommand(actor_id, chat_id, title)`, `DeleteChatCommand(actor_id, chat_id)`.

- `get_owned_chat(chats, actor_id, chat_id)` в `chat/access.py`: загружает чат; `None` или `chat.user_id != actor_id` → `NotFoundError`.
- `CreateChat`: `Chat.create(user_id=actor_id, title=ChatTitle(title) if title is not None else None)`, `add`, `commit`.
- `ListChats`: `list_by_user(actor_id)`, порядок репозитория сохраняется.
- `GetChat`, `RenameChat`, `DeleteChat`: сначала `get_owned_chat`; rename валидирует `ChatTitle` и вызывает `chat.rename`; delete вызывает `chats.delete` и `commit`.
- Для отсутствующего/чужого чата во всех операциях — `NotFoundError`.

### Message

```python
@dataclass(frozen=True, slots=True)
class MessageView:
    id: MessageId
    chat_id: ChatId
    role: MessageRole
    content: str
    created_at: datetime
    metadata: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ListMessagesQuery:
    actor_id: UserId
    chat_id: ChatId
    limit: int = 50
    offset: int = 0
```

- `DEFAULT_MESSAGE_PAGE_SIZE = 50`, `MAX_MESSAGE_PAGE_SIZE = 100`.
- `ListMessages`: проверить `1 <= limit <= 100` и `offset >= 0` (иначе `ValidationError`), проверить владельца, вызвать `messages.list_by_chat`, вернуть `list[MessageView]`.
- `MessageView` создаётся копией `metadata`, чтобы не отдавать внутренний словарь.

События `SendMessage`:

```python
@dataclass(frozen=True, slots=True)
class MessageQueued:
    position: int


@dataclass(frozen=True, slots=True)
class MessageQueuePositionChanged:
    position: int


@dataclass(frozen=True, slots=True)
class MessageGenerationStarted:
    pass


@dataclass(frozen=True, slots=True)
class MessageDelta:
    text: str


@dataclass(frozen=True, slots=True)
class MessageCompleted:
    user_message: MessageView
    assistant_message: MessageView


@dataclass(frozen=True, slots=True)
class MessageFailed:
    code: ErrorCode
    message: str


type SendMessageEvent = (
    MessageQueued
    | MessageQueuePositionChanged
    | MessageGenerationStarted
    | MessageDelta
    | MessageCompleted
    | MessageFailed
)
```

`MessageCompleted` и `MessageFailed` — терминальные события; после их yield генератор завершается.

## Алгоритм `SendMessage`

`SendMessage(uow_factory, assistant, queue)` реализуется как async generator:

```python
async def __call__(self, command: SendMessageCommand) -> AsyncIterator[SendMessageEvent]:
    ...
```

1. Валидировать `MessageContent(command.content)`; ошибку отдать как `MessageFailed`.
2. Запомнить `requested_at = utc_now()`.
3. В read-only транзакции: проверить владельца чата, загрузить историю, закрыть транзакцию.
4. Построить `turns`:
   - `AssistantTurn(MessageRole.SYSTEM, SYSTEM_PROMPT)`;
   - последние `HISTORY_LIMIT = 20` сообщений истории с ролями `USER`/`ASSISTANT`;
   - новое сообщение пользователя.
5. `lease = await queue.enqueue()`; `QueueFullError` → `MessageFailed(code=QUEUE_FULL)`.
6. Итерировать `lease.updates()`:
   - первая позиция → `MessageQueued(position)`;
   - последующие изменения → `MessageQueuePositionChanged(position)`;
   - `acquired=True` → `MessageGenerationStarted()` и выход из цикла;
   - `QueueTimeoutError` → `MessageFailed(code=QUEUE_TIMEOUT)`.
7. Стримить `assistant.stream(turns)`:
   - накапливать текст и metadata;
   - для непустого `chunk.text` сразу yield `MessageDelta(text)`;
   - ошибку провайдера обернуть в `AssistantUnavailableError` → `MessageFailed(ASSISTANT_UNAVAILABLE)`;
   - `CancelledError` не перехватывать.
8. В `finally` освободить lease (`await lease.release()`), чтобы слот LLM освобождался до записи в БД. Перед yield терминального `MessageFailed` (таймаут очереди, ошибка LLM) также вызвать `release()`; контракт `release` идемпотентен, поэтому повторный вызов в `finally` безопасен.
9. Если накопленный ответ пустой/из одних пробелов — `MessageFailed(ASSISTANT_UNAVAILABLE)`, ничего не сохранять.
10. В одной write-транзакции:
    - повторно проверить владельца чата (чат могли удалить во время стрима);
    - создать сообщение пользователя с `created_at=requested_at`;
    - создать сообщение ассистента с `completed_at=utc_now()` и накопленным metadata;
    - добавить оба сообщения, вызвать `chat.touch(now=completed_at)`, `chats.save`, `commit`;
    - при `NotFoundError` → `MessageFailed(NOT_FOUND)`;
    - при ошибке commit → `MessageFailed(INTERNAL_ERROR)`, ничего не считать сохранённым.
11. Yield `MessageCompleted(user_message, assistant_message)`.

Обязательные свойства:

- при ошибке LLM, таймауте, переполнении очереди или отмене клиента в БД не пишется ничего;
- ровно один `commit` на успешную пару сообщений;
- lease освобождается при любом исходе; перед yield `MessageFailed` он уже освобождён, а `release` идемпотентен;
- интерфейс после терминального события всё равно должен закрыть async generator (`aclose`), чтобы не задерживать освобождение ресурсов при будущих изменениях реализации;
- `user_message.created_at <= assistant_message.created_at`;
- история для LLM не включает новое сообщение из БД (его там ещё нет) — оно добавляется в `turns` вручную;
- `SYSTEM_PROMPT` — короткая русскоязычная инструкция ассистенту по структурам данным и алгоритмам; хранится в `message/prompts.py` и легко меняется.

## Тесты

Добавить `pytest-asyncio` и `asyncio_mode = "auto"`; все тесты application — unit-тесты с in-memory фейками, без БД.

```text
tests/application/
├── conftest.py
├── fakes.py
├── user/test_use_cases.py
├── chat/test_use_cases.py
└── message/
    ├── test_list_messages.py
    └── test_send_message.py
```

Фейки:

- `FakeUserRepository`, `FakeChatRepository`, `FakeMessageRepository` с автоинкрементными id, сортировкой как в SQLAlchemy-репозиториях и возможностью инъекции ошибок.
- `FakeUnitOfWorkFactory` с общим хранилищем; каждый UoW фиксирует `commit`/`rollback`.
- `FakePasswordHasher` (async), `FakeAccessTokenService`.
- `FakeAssistantGateway`: настраиваемые чанки, ошибка, callback после первого чанка (для удаления чата во время стрима), запись полученных `turns`.
- `FakeAssistantQueue`/`FakeAssistantLease`: настраиваемая последовательность `QueueUpdate`, `QueueFullError`, `QueueTimeoutError`, запись `release`.

Обязательные сценарии:

- user: успешная регистрация и логин; хэш не равен паролю; дубликат логина → `ConflictError`; неверный логин/пароль → `AuthenticationError`; невалидные login/name/password → `ValidationError`; профиль, переименование, смена пароля (успех, неверный текущий пароль, невалидный новый).
- chat: создание с default/explicit title; список только своих чатов; get/rename/delete своего чата; чужой и отсутствующий чат → `NotFoundError`; невалидный title.
- messages: список с limit/offset; невалидные limit/offset; чужой чат → `NotFoundError`.
- send message:
  - happy path: порядок событий `queued/position → started → delta... → completed`; оба сообщения сохранены одной транзакцией; metadata и роли корректны; lease освобождён; чат обновлён;
  - немедленный слот: нет `queued`, сразу `started`;
  - очередь переполнена: `MessageFailed(QUEUE_FULL)`, нет записи, lease не создан;
  - таймаут: `MessageFailed(QUEUE_TIMEOUT)`, lease освобождён, нет записи;
  - ошибка LLM после нескольких дельт: дельты, затем `MessageFailed(ASSISTANT_UNAVAILABLE)`, нет записи, lease освобождён;
  - пустой/whitespace ответ: `MessageFailed(ASSISTANT_UNAVAILABLE)`, нет записи;
  - отмена клиента во время ожидания/стрима: `CancelledError` пробрасывается, lease освобождён, нет записи;
  - чат удалён во время стрима: `MessageFailed(NOT_FOUND)`, нет записи;
  - ошибка commit: `MessageFailed(INTERNAL_ERROR)`, нет `completed`;
  - история ограничена последними 20 сообщениями и содержит system prompt;
  - в историю LLM не попадают `SYSTEM`-сообщения из БД.

## Порядок работ

1. Добавить `pytest-asyncio` в dev-зависимости и настройки pytest.
2. Реализовать `application/common/errors.py`, `uow.py`, `security.py` и их `__init__.py`.
3. Реализовать `user/value_objects.py`, `user/dto.py`, `user/use_cases.py`, `user/__init__.py`.
4. Реализовать `chat/dto.py`, `chat/access.py`, `chat/use_cases.py`, `chat/__init__.py`.
5. Реализовать `message/dto.py`, `message/ports.py`, `message/prompts.py`, `message/list_messages.py`, `message/send_message.py`, `message/__init__.py`.
6. Написать фейки и unit-тесты application.
7. Прогнать проверки и исправить замечания.

## Проверка

```bash
uv run ruff check src/dsa_assistant/application tests/application
uv run ruff format --check src/dsa_assistant/application tests/application
uv run mypy src/dsa_assistant/application
uv run pytest tests/application
uv run pytest
```

Дополнительно проверить отсутствие инфраструктурных зависимостей в application:

```bash
rg "fastapi|sqlalchemy|asyncpg|pydantic|dsa_assistant\.(infra|interfaces)" src/dsa_assistant/application
```

Команда не должна находить совпадений.

## Вне scope и риски

- In-process очередь не переживает рестарт и не координируется между несколькими worker'ами; при необходимости — отдельный план на БД/Redis-очередь.
- `MessageRepository.list_by_chat` загружает всю историю, application берёт последние 20. Для больших чатов позже добавить `list_recent` в доменный порт и SQL-реализацию.
- Ответ сохраняется только после полного стрима: при падении БД после ответа клиент увидит `MessageFailed(INTERNAL_ERROR)`, хотя уже получил текст. Это выбранный компромисс.
- Логины сейчас регистрозависимы (домен `Login` не нормализует регистр, unique-ограничение БД тоже). Case-insensitive login — отдельное изменение домена.
- JWT без refresh и без отзыва: logout и смена пароля не инвалидируют уже выданные токены. При необходимости — token version/denylist отдельным планом.
- Интерфейсный слой должен сам вызвать `AccessTokenService.verify` и передать `actor_id`; use case'ы доверяют этому значению.
- Ошибки `SendMessage` передаются in-band событием `MessageFailed`; SSE/WebSocket должен маппить их в error-событие. Для HTTP 404 до открытия стрима интерфейс может предварительно вызвать `GetChat`.
- Автогенерация названия чата по первому сообщению, редактирование/удаление сообщений, idempotency-key для повторной отправки и refresh-токены в этот план не входят.
