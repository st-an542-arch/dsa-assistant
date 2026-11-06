"""Эндпоинты сообщений диалога и потокового ответа ассистента."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from dsa_assistant.application.chat.dto import GetChatQuery
from dsa_assistant.application.chat.use_cases import GetChat
from dsa_assistant.application.message.dto import (
    DEFAULT_MESSAGE_PAGE_SIZE,
    MAX_MESSAGE_PAGE_SIZE,
    ListMessagesQuery,
    SendMessageCommand,
)
from dsa_assistant.application.message.list_messages import ListMessages
from dsa_assistant.domain.common.ids import ChatId
from dsa_assistant.domain.message.value_objects import MessageContent
from dsa_assistant.interfaces.api.deps import (
    ContainerDep,
    CurrentUserId,
    get_get_chat,
    get_list_messages,
    get_send_message,
)
from dsa_assistant.interfaces.api.schemas import MessageResponse, SendMessageRequest
from dsa_assistant.interfaces.api.sse import event_stream

router = APIRouter(prefix="/chats/{chat_id}/messages", tags=["messages"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


@router.get("", response_model=list[MessageResponse])
async def list_messages(
    chat_id: int,
    actor_id: CurrentUserId,
    use_case: Annotated[ListMessages, Depends(get_list_messages)],
    limit: Annotated[int, Query(ge=1, le=MAX_MESSAGE_PAGE_SIZE)] = DEFAULT_MESSAGE_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MessageResponse]:
    """Возвращает страницу сообщений диалога в хронологическом порядке."""
    messages = await use_case(
        ListMessagesQuery(
            actor_id=actor_id,
            chat_id=ChatId(chat_id),
            limit=limit,
            offset=offset,
        )
    )
    return [MessageResponse.from_view(message) for message in messages]


@router.post("/stream")
async def stream_message(
    chat_id: int,
    request: SendMessageRequest,
    actor_id: CurrentUserId,
    get_chat: Annotated[GetChat, Depends(get_get_chat)],
    container: ContainerDep,
) -> StreamingResponse:
    """Проверяет запрос и отдаёт ответ ассистента потоком SSE."""
    resolved_chat_id = ChatId(chat_id)
    await get_chat(GetChatQuery(actor_id=actor_id, chat_id=resolved_chat_id))
    MessageContent(request.content)
    send_message = get_send_message(container)

    events = send_message(
        SendMessageCommand(
            actor_id=actor_id,
            chat_id=resolved_chat_id,
            content=request.content,
        )
    )
    return StreamingResponse(
        event_stream(events),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
