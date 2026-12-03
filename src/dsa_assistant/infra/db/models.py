"""ORM-модели схемы базы данных: users, chats, messages."""

import enum
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dsa_assistant.domain.message.enums import MessageRole
from dsa_assistant.infra.db.base import Base


def _enum_values(items: Sequence[enum.Enum]) -> list[str]:
    """Значения членов перечисления для хранения в БД (не их имена)."""
    return [item.value for item in items]


class User(Base):
    """Пользователь системы."""

    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    user_name: Mapped[str] = mapped_column(String(50))
    login: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    chats: Mapped[list["Chat"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Chat(Base):
    """Диалог пользователя с нейросетью."""

    __tablename__ = "chats"

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    chat_id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.user_id", ondelete="CASCADE"),
    )
    title: Mapped[str] = mapped_column(
        String(255),
        default="Новый диалог",
        server_default=text("'Новый диалог'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    # onupdate — небольшое удобство на уровне ORM:
    # время обновления проставляется при изменении строки
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="chats")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="chat",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("idx_chats_user_id", "user_id"),
        Index("idx_chats_deleted_at", "user_id", "deleted_at"),
    )


class Message(Base):
    """Сообщение в диалоге."""

    __tablename__ = "messages"

    message_id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    chat_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("chats.chat_id", ondelete="CASCADE"),
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(
            MessageRole,
            name="message_role",
            values_callable=_enum_values,
        ),
    )
    content: Mapped[str] = mapped_column(Text)
    # Имя "metadata" зарезервировано в declarative,
    # поэтому атрибут называется metadata_, а колонка в БД — "metadata"
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata",
        JSONB,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    chat: Mapped["Chat"] = relationship(back_populates="messages")

    __table_args__ = (Index("idx_messages_chat_id_created_at", "chat_id", "created_at"),)
