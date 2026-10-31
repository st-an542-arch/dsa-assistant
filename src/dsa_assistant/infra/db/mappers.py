"""Преобразование доменных сущностей в ORM-модели и обратно."""

from dsa_assistant.domain.chat.entities import Chat
from dsa_assistant.domain.chat.value_objects import ChatTitle
from dsa_assistant.domain.common.ids import ChatId, MessageId, UserId
from dsa_assistant.domain.message.entities import Message
from dsa_assistant.domain.message.value_objects import MessageContent
from dsa_assistant.domain.user.entities import User
from dsa_assistant.domain.user.value_objects import Login, PasswordHash, UserName
from dsa_assistant.infra.db import models as orm


def user_to_domain(row: orm.User) -> User:
    """Создаёт доменного пользователя по ORM-строке."""
    return User(
        id=UserId(row.user_id),
        login=Login(row.login),
        user_name=UserName(row.user_name),
        password_hash=PasswordHash(row.password_hash),
        created_at=row.created_at,
    )


def user_to_orm(user: User) -> orm.User:
    """Создаёт ORM-строку по доменному пользователю."""
    return orm.User(
        user_id=user.id,
        login=user.login.value,
        user_name=user.user_name.value,
        password_hash=user.password_hash.value,
        created_at=user.created_at,
    )


def chat_to_domain(row: orm.Chat) -> Chat:
    """Создаёт доменный диалог по ORM-строке."""
    return Chat(
        id=ChatId(row.chat_id),
        user_id=UserId(row.user_id),
        title=ChatTitle(row.title),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def chat_to_orm(chat: Chat) -> orm.Chat:
    """Создаёт ORM-строку по доменному диалогу."""
    return orm.Chat(
        chat_id=chat.id,
        user_id=chat.user_id,
        title=chat.title.value,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
    )


def message_to_domain(row: orm.Message) -> Message:
    """Создаёт доменное сообщение по ORM-строке."""
    return Message(
        id=MessageId(row.message_id),
        chat_id=ChatId(row.chat_id),
        role=row.role,
        content=MessageContent(row.content),
        created_at=row.created_at,
        metadata=dict(row.metadata_ or {}),
    )


def message_to_orm(message: Message) -> orm.Message:
    """Создаёт ORM-строку по доменному сообщению."""
    return orm.Message(
        message_id=message.id,
        chat_id=message.chat_id,
        role=message.role,
        content=message.content.value,
        created_at=message.created_at,
        metadata_=dict(message.metadata),
    )
