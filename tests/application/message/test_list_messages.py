"""Unit-тесты сценария получения сообщений диалога."""

from datetime import timedelta

import pytest

from application.fakes import (
    BASE_TIME,
    FakeUnitOfWorkFactory,
    InMemoryStore,
    seed_chat,
    seed_message,
)
from dsa_assistant.application.message.dto import (
    DEFAULT_MESSAGE_PAGE_SIZE,
    MAX_MESSAGE_PAGE_SIZE,
    ListMessagesQuery,
)
from dsa_assistant.application.message.list_messages import ListMessages
from dsa_assistant.domain.common.errors import NotFoundError, ValidationError
from dsa_assistant.domain.common.ids import ChatId, UserId

OWNER_ID = UserId(1)


async def test_list_messages_applies_limit_and_offset(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """Сообщения возвращаются в хронологическом порядке с учётом страницы."""
    seed_chat(store, OWNER_ID)
    first = seed_message(store, ChatId(1), content="Первое", created_at=BASE_TIME)
    second = seed_message(
        store,
        ChatId(1),
        content="Второе",
        metadata={"source": "test"},
        created_at=BASE_TIME + timedelta(seconds=1),
    )
    third = seed_message(
        store,
        ChatId(1),
        content="Третье",
        created_at=BASE_TIME + timedelta(seconds=2),
    )

    views = await ListMessages(uow_factory)(
        ListMessagesQuery(
            actor_id=OWNER_ID,
            chat_id=ChatId(1),
            limit=2,
            offset=1,
        )
    )

    assert [view.id for view in views] == [second.id, third.id]
    assert first.id not in [view.id for view in views]
    assert views[0].content == "Второе"
    assert views[0].metadata == {"source": "test"}
    assert views[0].metadata is not store.messages[second.id].metadata


async def test_list_messages_uses_default_page(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
) -> None:
    """По умолчанию используется размер страницы 50."""
    seed_chat(store, OWNER_ID)
    seed_message(store, ChatId(1))

    views = await ListMessages(uow_factory)(ListMessagesQuery(actor_id=OWNER_ID, chat_id=ChatId(1)))

    assert len(views) == 1
    assert DEFAULT_MESSAGE_PAGE_SIZE == 50


@pytest.mark.parametrize(
    ("limit", "offset"),
    [
        (0, 0),
        (MAX_MESSAGE_PAGE_SIZE + 1, 0),
        (DEFAULT_MESSAGE_PAGE_SIZE, -1),
    ],
)
async def test_list_messages_rejects_invalid_page(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    limit: int,
    offset: int,
) -> None:
    """Невалидные limit и offset отклоняются до проверки доступа."""
    seed_chat(store, OWNER_ID)

    with pytest.raises(ValidationError):
        await ListMessages(uow_factory)(
            ListMessagesQuery(
                actor_id=OWNER_ID,
                chat_id=ChatId(1),
                limit=limit,
                offset=offset,
            )
        )


@pytest.mark.parametrize("chat_id", [ChatId(2), ChatId(999)])
async def test_list_messages_hides_foreign_and_missing_chats(
    store: InMemoryStore,
    uow_factory: FakeUnitOfWorkFactory,
    chat_id: ChatId,
) -> None:
    """Чужой и отсутствующий диалоги дают NotFoundError."""
    seed_chat(store, UserId(2))

    with pytest.raises(NotFoundError):
        await ListMessages(uow_factory)(ListMessagesQuery(actor_id=OWNER_ID, chat_id=chat_id))
