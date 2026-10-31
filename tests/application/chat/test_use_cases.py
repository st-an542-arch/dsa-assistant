"""Unit-тесты сценариев работы с диалогами."""

from datetime import timedelta

import pytest

from application.fakes import (
    BASE_TIME,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    seed_chat,
    seed_message,
)
from dsa_assistant.application.chat.dto import (
    CreateChatCommand,
    DeleteChatCommand,
    GetChatQuery,
    ListChatsQuery,
    RenameChatCommand,
)
from dsa_assistant.application.chat.use_cases import (
    CreateChat,
    DeleteChat,
    GetChat,
    ListChats,
    RenameChat,
)
from dsa_assistant.domain.chat.value_objects import DEFAULT_CHAT_TITLE
from dsa_assistant.domain.common.errors import NotFoundError, ValidationError
from dsa_assistant.domain.common.ids import ChatId, UserId

OWNER_ID = UserId(1)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (None, DEFAULT_CHAT_TITLE),
        ("  Алгоритмы  ", "Алгоритмы"),
    ],
)
async def test_create_chat(
    uow_factory: FakeUnitOfWorkFactory,
    title: str | None,
    expected: str,
) -> None:
    """Диалог создаётся со стандартным или явно заданным названием."""
    view = await CreateChat(uow_factory)(CreateChatCommand(actor_id=OWNER_ID, title=title))

    assert view.id == ChatId(1)
    assert view.title == expected
    assert uow_factory.store.chats[ChatId(1)].title.value == expected
    assert uow_factory.commit_count == 1


async def test_list_chats_returns_only_owner_chats_newest_first(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Список содержит только диалоги пользователя в порядке репозитория."""
    older = seed_chat(store, OWNER_ID, title="Старый", created_at=BASE_TIME)
    newer = seed_chat(
        store,
        OWNER_ID,
        title="Новый",
        created_at=BASE_TIME + timedelta(minutes=1),
    )
    seed_chat(store, UserId(2), title="Чужой", created_at=BASE_TIME)

    views = await ListChats(uow_factory)(ListChatsQuery(actor_id=OWNER_ID))

    assert [view.id for view in views] == [newer.id, older.id]


async def test_get_chat(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Владелец получает свой диалог."""
    chat = seed_chat(store, OWNER_ID, title="Алгоритмы")

    view = await GetChat(uow_factory)(GetChatQuery(actor_id=OWNER_ID, chat_id=ChatId(1)))

    assert view.id == chat.id
    assert view.title == "Алгоритмы"


@pytest.mark.parametrize("chat_id", [ChatId(2), ChatId(999)])
async def test_get_chat_hides_foreign_and_missing_chats(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    chat_id: ChatId,
) -> None:
    """Чужой и отсутствующий диалоги неразличимы."""
    seed_chat(store, UserId(2), title="Чужой")

    with pytest.raises(NotFoundError):
        await GetChat(uow_factory)(GetChatQuery(actor_id=OWNER_ID, chat_id=chat_id))


async def test_rename_chat(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Переименование сохраняет нормализованное название и время изменения."""
    chat = seed_chat(store, OWNER_ID, title="Старое", created_at=BASE_TIME)

    view = await RenameChat(uow_factory)(
        RenameChatCommand(
            actor_id=OWNER_ID,
            chat_id=ChatId(1),
            title="  Новое  ",
        )
    )

    assert view.title == "Новое"
    assert view.updated_at > chat.created_at
    assert store.chats[ChatId(1)].title.value == "Новое"
    assert uow_factory.commit_count == 1


async def test_rename_chat_rejects_invalid_title(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Пустое название отклоняется."""
    seed_chat(store, OWNER_ID)

    with pytest.raises(ValidationError):
        await RenameChat(uow_factory)(
            RenameChatCommand(actor_id=OWNER_ID, chat_id=ChatId(1), title="   ")
        )

    assert uow_factory.commit_count == 0


async def test_rename_chat_hides_foreign_chat_before_title_validation(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Чужой диалог даёт NotFound даже при невалидном названии."""
    seed_chat(store, UserId(2))

    with pytest.raises(NotFoundError):
        await RenameChat(uow_factory)(
            RenameChatCommand(actor_id=OWNER_ID, chat_id=ChatId(1), title="   ")
        )


async def test_delete_chat_removes_messages(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Удаление диалога удаляет и его сообщения."""
    chat = seed_chat(store, OWNER_ID)
    seed_message(store, ChatId(1), content="Вопрос")
    seed_message(store, ChatId(1), content="Ответ")

    await DeleteChat(uow_factory)(DeleteChatCommand(actor_id=OWNER_ID, chat_id=ChatId(1)))

    assert chat.id not in uow_factory.store.chats
    assert uow_factory.store.messages == {}
    assert uow_factory.commit_count == 1


@pytest.mark.parametrize("chat_id", [ChatId(2), ChatId(999)])
async def test_delete_chat_hides_foreign_and_missing_chats(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    chat_id: ChatId,
) -> None:
    """Чужой и отсутствующий диалоги не удаляются."""
    seed_chat(store, UserId(2))

    with pytest.raises(NotFoundError):
        await DeleteChat(uow_factory)(DeleteChatCommand(actor_id=OWNER_ID, chat_id=chat_id))

    assert uow_factory.commit_count == 0
