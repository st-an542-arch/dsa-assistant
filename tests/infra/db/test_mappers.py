"""Тесты преобразования доменных сущностей в ORM-модели и обратно."""

from datetime import UTC, datetime

from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.value_objects import ChatTitle
from dsa_assistant.domain.common.ids import ChatId, MessageId, UserId
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.domain.message.value_objects import MessageContent
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login, PasswordHash, UserName
from dsa_assistant.infra.db import mappers

CREATED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def test_user_round_trip() -> None:
    """Поля пользователя сохраняются при прямом и обратном маппинге."""
    user = User.create(
        login=Login("  ivan_01  "),
        user_name=UserName("  Иван  "),
        password_hash=PasswordHash("hash"),
        created_at=CREATED_AT,
    )

    row = mappers.user_to_orm(user)

    assert row.user_id is None
    assert row.login == "ivan_01"
    assert row.user_name == "Иван"
    assert row.password_hash == "hash"
    assert row.created_at == CREATED_AT

    row.user_id = 42
    restored = mappers.user_to_domain(row)

    assert restored.id == UserId(42)
    assert restored.login == user.login
    assert restored.user_name == user.user_name
    assert restored.password_hash == user.password_hash
    assert restored.created_at == CREATED_AT


def test_chat_round_trip() -> None:
    """Поля диалога сохраняются при прямом и обратном маппинге."""
    chat = Chat.create(
        user_id=UserId(7),
        title=ChatTitle("  Алгоритмы  "),
        now=CREATED_AT,
    )

    row = mappers.chat_to_orm(chat)

    assert row.chat_id is None
    assert row.user_id == 7
    assert row.title == "Алгоритмы"
    assert row.created_at == CREATED_AT
    assert row.updated_at == CREATED_AT

    row.chat_id = 5
    restored = mappers.chat_to_domain(row)

    assert restored.id == ChatId(5)
    assert restored.user_id == UserId(7)
    assert restored.title == ChatTitle("Алгоритмы")
    assert restored.created_at == CREATED_AT
    assert restored.updated_at == CREATED_AT


def test_message_round_trip() -> None:
    """Поля сообщения и metadata сохраняются при маппинге копией."""
    metadata = {"model": "test", "tokens": 10}
    message = Message.create(
        chat_id=ChatId(5),
        role=MessageRole.USER,
        content=MessageContent("Привет"),
        metadata=metadata,
        created_at=CREATED_AT,
    )

    row = mappers.message_to_orm(message)

    assert row.message_id is None
    assert row.chat_id == 5
    assert row.role is MessageRole.USER
    assert row.content == "Привет"
    assert row.metadata_ == metadata
    assert row.metadata_ is not metadata
    assert row.created_at == CREATED_AT

    row.message_id = 11
    restored = mappers.message_to_domain(row)

    assert restored.id == MessageId(11)
    assert restored.chat_id == ChatId(5)
    assert restored.role is MessageRole.USER
    assert restored.content == MessageContent("Привет")
    assert restored.metadata == metadata
    assert restored.metadata is not metadata
    assert restored.created_at == CREATED_AT


def test_message_none_metadata_becomes_empty_dict() -> None:
    """Пустой metadata в БД превращается в пустой словарь домена."""
    message = Message.create(
        chat_id=ChatId(5),
        role=MessageRole.ASSISTANT,
        content=MessageContent("Ответ"),
        created_at=CREATED_AT,
    )
    row = mappers.message_to_orm(message)
    row.message_id = 11
    row.metadata_ = None

    restored = mappers.message_to_domain(row)

    assert restored.metadata == {}
