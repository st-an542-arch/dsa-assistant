"""Сценарии, DTO и порты работы с сообщениями."""

from dsa_assistant.application.message.dto import (
    DEFAULT_MESSAGE_PAGE_SIZE,
    MAX_MESSAGE_PAGE_SIZE,
    ListMessagesQuery,
    MessageCompleted,
    MessageDelta,
    MessageFailed,
    MessageGenerationStarted,
    MessageQueued,
    MessageQueuePositionChanged,
    MessageView,
    SendMessageCommand,
    SendMessageEvent,
)
from dsa_assistant.application.message.list_messages import ListMessages
from dsa_assistant.application.message.ports import (
    AssistantChunk,
    AssistantGateway,
    AssistantLease,
    AssistantQueue,
    AssistantTurn,
    QueueUpdate,
)
from dsa_assistant.application.message.prompts import HISTORY_LIMIT, SYSTEM_PROMPT
from dsa_assistant.application.message.send_message import SendMessage

__all__ = [
    "DEFAULT_MESSAGE_PAGE_SIZE",
    "HISTORY_LIMIT",
    "MAX_MESSAGE_PAGE_SIZE",
    "SYSTEM_PROMPT",
    "AssistantChunk",
    "AssistantGateway",
    "AssistantLease",
    "AssistantQueue",
    "AssistantTurn",
    "ListMessages",
    "ListMessagesQuery",
    "MessageCompleted",
    "MessageDelta",
    "MessageFailed",
    "MessageGenerationStarted",
    "MessageQueuePositionChanged",
    "MessageQueued",
    "MessageView",
    "QueueUpdate",
    "SendMessage",
    "SendMessageCommand",
    "SendMessageEvent",
]
