"""In-memory фейки портов приложения для unit-тестов."""

import asyncio
import copy
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from dsa_assistant.application.common.errors import InvalidTokenError
from dsa_assistant.application.message.ports import (
    AssistantChunk,
    AssistantLease,
    AssistantTurn,
    QueueUpdate,
)
from dsa_assistant.domain.chat.entities import Chat, DeletedChat
from dsa_assistant.domain.chat.value_objects import ChatTitle
from dsa_assistant.domain.common.errors import ConflictError, NotFoundError
from dsa_assistant.domain.common.ids import ChatId, MessageId, UserId
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.domain.message.value_objects import MessageContent
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login, PasswordHash, UserName

HASH_PREFIX = "hashed:"
BASE_TIME = datetime(2026, 1, 1, tzinfo=UTC)


@dataclass(slots=True)
class InMemoryStore:
    """Общее хранилище, разделяемое репозиториями и единицами работы."""

    users: dict[UserId, User] = field(default_factory=dict)
    chats: dict[ChatId, Chat] = field(default_factory=dict)
    messages: dict[MessageId, Message] = field(default_factory=dict)
    # Корзина: удалённые диалоги пользователя и их сообщения.
    deleted: dict[UserId, dict[ChatId, tuple[Chat, dict[MessageId, Message], datetime]]] = field(
        default_factory=dict
    )
    next_user_id: int = 1
    next_chat_id: int = 1
    next_message_id: int = 1


class FakeUnitOfWork:
    """Единица работы над копией хранилища с публикацией при commit."""

    def __init__(self, factory: "FakeUnitOfWorkFactory") -> None:
        self._factory = factory
        self._store: InMemoryStore | None = None
        self._committed = False
        self._rolled_back = False

    def _require_store(self) -> InMemoryStore:
        if self._store is None:
            raise RuntimeError("Единица работы ещё не открыта")
        return self._store

    @property
    def users(self) -> "FakeUserRepository":
        return FakeUserRepository(self._require_store(), self._factory.repo_errors)

    @property
    def chats(self) -> "FakeChatRepository":
        return FakeChatRepository(self._require_store(), self._factory.repo_errors)

    @property
    def messages(self) -> "FakeMessageRepository":
        return FakeMessageRepository(self._require_store(), self._factory.repo_errors)

    async def __aenter__(self) -> "FakeUnitOfWork":
        self._store = copy.deepcopy(self._factory.store)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: Any,
    ) -> bool | None:
        if not self._committed and not self._rolled_back:
            self._rolled_back = True
            self._factory.rollback_count += 1
        return None

    async def commit(self) -> None:
        store = self._require_store()
        if self._factory.commit_error is not None:
            raise self._factory.commit_error
        target = self._factory.store
        target.users = store.users
        target.chats = store.chats
        target.messages = store.messages
        target.deleted = store.deleted
        target.next_user_id = store.next_user_id
        target.next_chat_id = store.next_chat_id
        target.next_message_id = store.next_message_id
        self._factory.commit_count += 1
        self._committed = True

    async def rollback(self) -> None:
        if not self._committed and not self._rolled_back:
            self._rolled_back = True
            self._factory.rollback_count += 1


class FakeUnitOfWorkFactory:
    """Создаёт единицы работы над одним in-memory хранилищем."""

    def __init__(
        self,
        store: InMemoryStore | None = None,
        *,
        commit_error: Exception | None = None,
        repo_errors: dict[str, Exception] | None = None,
    ) -> None:
        self.store = store if store is not None else InMemoryStore()
        self.commit_error = commit_error
        self.repo_errors = dict(repo_errors) if repo_errors is not None else {}
        self.commit_count = 0
        self.rollback_count = 0
        self.unit_of_works: list[FakeUnitOfWork] = []

    def __call__(self) -> FakeUnitOfWork:
        uow = FakeUnitOfWork(self)
        self.unit_of_works.append(uow)
        return uow


class _FakeRepository:
    def __init__(self, store: InMemoryStore, errors: dict[str, Exception]) -> None:
        self._store = store
        self._errors = errors

    def _raise_if_configured(self, operation: str) -> None:
        error = self._errors.get(operation)
        if error is not None:
            raise error


class FakeUserRepository(_FakeRepository):
    """In-memory реализация репозитория пользователей."""

    async def add(self, user: User) -> User:
        self._raise_if_configured("users.add")
        if any(existing.login == user.login for existing in self._store.users.values()):
            raise ConflictError("Пользователь с таким логином уже существует")
        if user.id is None:
            user.id = UserId(self._store.next_user_id)
            self._store.next_user_id += 1
        self._store.users[user.id] = user
        return user

    async def get(self, user_id: UserId) -> User | None:
        self._raise_if_configured("users.get")
        return self._store.users.get(user_id)

    async def get_by_login(self, login: Login) -> User | None:
        self._raise_if_configured("users.get_by_login")
        for user in self._store.users.values():
            if user.login == login:
                return user
        return None

    async def exists_by_login(self, login: Login) -> bool:
        self._raise_if_configured("users.exists_by_login")
        return any(user.login == login for user in self._store.users.values())

    async def save(self, user: User) -> None:
        self._raise_if_configured("users.save")
        if user.id is None:
            raise ValueError("Нельзя сохранить пользователя без id")
        if user.id not in self._store.users:
            raise NotFoundError("Пользователь не найден")
        self._store.users[user.id] = user


class FakeChatRepository(_FakeRepository):
    """In-memory реализация репозитория диалогов."""

    async def add(self, chat: Chat) -> Chat:
        self._raise_if_configured("chats.add")
        if chat.id is None:
            chat.id = ChatId(self._store.next_chat_id)
            self._store.next_chat_id += 1
        self._store.chats[chat.id] = chat
        return chat

    async def get(self, chat_id: ChatId) -> Chat | None:
        self._raise_if_configured("chats.get")
        return self._store.chats.get(chat_id)

    async def list_by_user(self, user_id: UserId) -> list[Chat]:
        self._raise_if_configured("chats.list_by_user")
        chats = [chat for chat in self._store.chats.values() if chat.user_id == user_id]
        return sorted(
            chats,
            key=lambda chat: (chat.updated_at, chat.id or ChatId(0)),
            reverse=True,
        )

    async def save(self, chat: Chat) -> None:
        self._raise_if_configured("chats.save")
        if chat.id is None:
            raise ValueError("Нельзя сохранить диалог без id")
        if chat.id not in self._store.chats:
            raise NotFoundError("Диалог не найден")
        self._store.chats[chat.id] = chat

    async def delete(self, chat_id: ChatId, *, now: datetime) -> None:
        self._raise_if_configured("chats.delete")
        chat = self._store.chats.pop(chat_id, None)
        if chat is None:
            return
        messages = {
            message_id: message
            for message_id, message in self._store.messages.items()
            if message.chat_id == chat_id
        }
        for message_id in messages:
            del self._store.messages[message_id]
        self._store.deleted.setdefault(chat.user_id, {})[chat_id] = (chat, messages, now)

    async def list_deleted(self, user_id: UserId) -> list[DeletedChat]:
        self._raise_if_configured("chats.list_deleted")
        entries = self._store.deleted.get(user_id, {})
        return sorted(
            (
                DeletedChat(chat=chat, deleted_at=moment)
                for chat, _messages, moment in entries.values()
            ),
            key=lambda item: (item.deleted_at, item.chat.id or ChatId(0)),
            reverse=True,
        )

    async def restore(self, chat_id: ChatId, user_id: UserId) -> Chat | None:
        self._raise_if_configured("chats.restore")
        entries = self._store.deleted.get(user_id, {})
        entry = entries.pop(chat_id, None)
        if entry is None:
            return None
        chat, messages, _deleted_at = entry
        if not entries:
            del self._store.deleted[user_id]
        self._store.chats[chat.id] = chat
        self._store.messages.update(messages)
        return chat

    async def purge_deleted(self, before: datetime) -> int:
        self._raise_if_configured("chats.purge_deleted")
        removed = 0
        for user_id, entries in list(self._store.deleted.items()):
            for chat_id, (_chat, _messages, moment) in list(entries.items()):
                if moment < before:
                    del entries[chat_id]
                    removed += 1
            if not entries:
                del self._store.deleted[user_id]
        return removed


class FakeMessageRepository(_FakeRepository):
    """In-memory реализация репозитория сообщений."""

    async def add(self, message: Message) -> Message:
        self._raise_if_configured("messages.add")
        if message.id is None:
            message.id = MessageId(self._store.next_message_id)
            self._store.next_message_id += 1
        self._store.messages[message.id] = message
        return message

    async def list_by_chat(
        self,
        chat_id: ChatId,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Message]:
        self._raise_if_configured("messages.list_by_chat")
        messages = [
            message for message in self._store.messages.values() if message.chat_id == chat_id
        ]
        messages.sort(key=lambda message: (message.created_at, message.id or MessageId(0)))
        if limit is None:
            return messages[offset:]
        return messages[offset : offset + limit]


class FakePasswordHasher:
    """Детерминированный хэшер паролей для тестов."""

    def __init__(self, prefix: str = HASH_PREFIX) -> None:
        self._prefix = prefix
        self.hash_calls: list[str] = []
        self.verify_calls: list[tuple[str, PasswordHash]] = []
        self.hash_error: Exception | None = None
        self.verify_error: Exception | None = None

    async def hash(self, password: str) -> PasswordHash:
        if self.hash_error is not None:
            raise self.hash_error
        self.hash_calls.append(password)
        return PasswordHash(f"{self._prefix}{password}")

    async def verify(self, password: str, password_hash: PasswordHash) -> bool:
        if self.verify_error is not None:
            raise self.verify_error
        self.verify_calls.append((password, password_hash))
        return password_hash.value == f"{self._prefix}{password}"


class FakeAccessTokenService:
    """Выдаёт предсказуемые токены и хранит их соответствие пользователям."""

    def __init__(self) -> None:
        self.tokens: dict[str, UserId] = {}
        self.issued: list[UserId] = []

    def issue(self, user_id: UserId) -> str:
        token = f"token-{user_id}"
        self.tokens[token] = user_id
        self.issued.append(user_id)
        return token

    def verify(self, token: str) -> UserId:
        try:
            return self.tokens[token]
        except KeyError as exc:
            raise InvalidTokenError("Недействительный токен") from exc


class FakeAssistantGateway:
    """Потоковый ассистент с настраиваемыми чанками и ошибкой."""

    def __init__(
        self,
        chunks: Sequence[AssistantChunk] = (),
        *,
        error: Exception | None = None,
        after_first_chunk: Callable[[], Awaitable[None]] | None = None,
        stall_after_chunks: bool = False,
    ) -> None:
        self.chunks = list(chunks)
        self.error = error
        self.after_first_chunk = after_first_chunk
        self.stall_after_chunks = stall_after_chunks
        self.received_turns: list[list[AssistantTurn]] = []

    async def stream(self, turns: Sequence[AssistantTurn]) -> AsyncIterator[AssistantChunk]:
        self.received_turns.append(list(turns))
        for index, chunk in enumerate(self.chunks):
            yield chunk
            if index == 0 and self.after_first_chunk is not None:
                await self.after_first_chunk()
        if self.stall_after_chunks:
            await asyncio.Event().wait()
        if self.error is not None:
            raise self.error


class FakeAssistantLease:
    """Место в очереди с заданной последовательностью обновлений."""

    def __init__(
        self,
        updates: Sequence[QueueUpdate] = (),
        *,
        error: Exception | None = None,
        stall: bool = False,
    ) -> None:
        self._updates = list(updates)
        self._error = error
        self._stall = stall
        self.release_calls = 0
        self.released = False

    async def updates(self) -> AsyncIterator[QueueUpdate]:
        for update in self._updates:
            yield update
        if self._stall:
            await asyncio.Event().wait()
        if self._error is not None:
            raise self._error

    async def release(self) -> None:
        self.release_calls += 1
        self.released = True


class FakeAssistantQueue:
    """Очередь, выдающая подготовленные lease-объекты."""

    def __init__(
        self,
        updates: Sequence[QueueUpdate] = (QueueUpdate(position=0, acquired=True),),
        *,
        updates_error: Exception | None = None,
        stall: bool = False,
        enqueue_error: Exception | None = None,
    ) -> None:
        self._updates = list(updates)
        self._updates_error = updates_error
        self._stall = stall
        self._enqueue_error = enqueue_error
        self.leases: list[FakeAssistantLease] = []

    async def enqueue(self) -> AssistantLease:
        if self._enqueue_error is not None:
            raise self._enqueue_error
        lease = FakeAssistantLease(
            self._updates,
            error=self._updates_error,
            stall=self._stall,
        )
        self.leases.append(lease)
        return lease


def seed_user(
    store: InMemoryStore,
    *,
    login: str = "ivan",
    user_name: str = "Иван",
    password: str = "password1",
    password_hash: str | None = None,
) -> User:
    """Добавляет пользователя в хранилище с назначенным id."""
    user_id = UserId(store.next_user_id)
    store.next_user_id += 1
    user = User(
        id=user_id,
        login=Login(login),
        user_name=UserName(user_name),
        password_hash=PasswordHash(
            password_hash if password_hash is not None else f"{HASH_PREFIX}{password}"
        ),
        created_at=BASE_TIME + timedelta(minutes=user_id),
    )
    store.users[user_id] = user
    return user


def seed_chat(
    store: InMemoryStore,
    user_id: UserId,
    *,
    title: str = "Диалог",
    created_at: datetime | None = None,
) -> Chat:
    """Добавляет диалог в хранилище с назначенным id."""
    chat_id = ChatId(store.next_chat_id)
    store.next_chat_id += 1
    moment = created_at if created_at is not None else BASE_TIME + timedelta(seconds=chat_id)
    chat = Chat(
        id=chat_id,
        user_id=user_id,
        title=ChatTitle(title),
        created_at=moment,
        updated_at=moment,
    )
    store.chats[chat_id] = chat
    return chat


def seed_message(
    store: InMemoryStore,
    chat_id: ChatId,
    *,
    role: MessageRole = MessageRole.USER,
    content: str = "Сообщение",
    metadata: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> Message:
    """Добавляет сообщение в хранилище с назначенным id."""
    message_id = MessageId(store.next_message_id)
    store.next_message_id += 1
    message = Message(
        id=message_id,
        chat_id=chat_id,
        role=role,
        content=MessageContent(content),
        created_at=(
            created_at if created_at is not None else BASE_TIME + timedelta(seconds=message_id)
        ),
        metadata=dict(metadata) if metadata is not None else {},
    )
    store.messages[message_id] = message
    return message


def queue_updates(*positions: int) -> list[QueueUpdate]:
    """Строит последовательность позиций очереди и выдачи слота."""
    return [QueueUpdate(position=position, acquired=False) for position in positions] + [
        QueueUpdate(position=0, acquired=True)
    ]


__all__ = [
    "BASE_TIME",
    "HASH_PREFIX",
    "FakeAccessTokenService",
    "FakeAssistantGateway",
    "FakeAssistantLease",
    "FakeAssistantQueue",
    "FakeChatRepository",
    "FakeMessageRepository",
    "FakePasswordHasher",
    "FakeUnitOfWork",
    "FakeUnitOfWorkFactory",
    "FakeUserRepository",
    "InMemoryStore",
    "queue_updates",
    "seed_chat",
    "seed_message",
    "seed_user",
]
