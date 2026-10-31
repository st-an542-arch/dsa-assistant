"""Сценарии, DTO и проверка доступа к диалогам."""

from dsa_assistant.application.chat.access import get_owned_chat
from dsa_assistant.application.chat.dto import (
    ChatView,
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

__all__ = [
    "ChatView",
    "CreateChat",
    "CreateChatCommand",
    "DeleteChat",
    "DeleteChatCommand",
    "GetChat",
    "GetChatQuery",
    "ListChats",
    "ListChatsQuery",
    "RenameChat",
    "RenameChatCommand",
    "get_owned_chat",
]
