"""Эндпоинты диалогов пользователя."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from dsa_assistant.application.chat.dto import (
    CreateChatCommand,
    DeleteChatCommand,
    GetChatQuery,
    ListChatsQuery,
    ListTrashQuery,
    RenameChatCommand,
    RestoreChatCommand,
)
from dsa_assistant.application.chat.use_cases import (
    CreateChat,
    DeleteChat,
    GetChat,
    ListChats,
    ListTrash,
    RenameChat,
    RestoreChat,
)
from dsa_assistant.domain.common.ids import ChatId
from dsa_assistant.interfaces.api.deps import (
    CurrentUserId,
    get_create_chat,
    get_delete_chat,
    get_get_chat,
    get_list_chats,
    get_list_trash,
    get_rename_chat,
    get_restore_chat,
)
from dsa_assistant.interfaces.api.schemas import (
    ChatResponse,
    CreateChatRequest,
    RenameChatRequest,
    TrashChatResponse,
)

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ChatResponse])
async def list_chats(
    actor_id: CurrentUserId,
    use_case: Annotated[ListChats, Depends(get_list_chats)],
) -> list[ChatResponse]:
    """Возвращает диалоги текущего пользователя."""
    chats = await use_case(ListChatsQuery(actor_id=actor_id))
    return [ChatResponse.from_view(chat) for chat in chats]


@router.post("", response_model=ChatResponse, status_code=status.HTTP_201_CREATED)
async def create_chat(
    request: CreateChatRequest,
    actor_id: CurrentUserId,
    use_case: Annotated[CreateChat, Depends(get_create_chat)],
) -> ChatResponse:
    """Создаёт новый диалог."""
    chat = await use_case(CreateChatCommand(actor_id=actor_id, title=request.title))
    return ChatResponse.from_view(chat)


@router.get("/trash", response_model=list[TrashChatResponse])
async def list_trash(
    actor_id: CurrentUserId,
    use_case: Annotated[ListTrash, Depends(get_list_trash)],
) -> list[TrashChatResponse]:
    """Возвращает удалённые диалоги пользователя."""
    deleted = await use_case(ListTrashQuery(actor_id=actor_id))
    return [TrashChatResponse.from_trash_view(item) for item in deleted]


@router.post("/{chat_id}/restore", response_model=ChatResponse)
async def restore_chat(
    chat_id: int,
    actor_id: CurrentUserId,
    use_case: Annotated[RestoreChat, Depends(get_restore_chat)],
) -> ChatResponse:
    """Возвращает удалённый диалог пользователя из корзины."""
    chat = await use_case(RestoreChatCommand(actor_id=actor_id, chat_id=ChatId(chat_id)))
    return ChatResponse.from_view(chat)


@router.get("/{chat_id}", response_model=ChatResponse)
async def get_chat(
    chat_id: int,
    actor_id: CurrentUserId,
    use_case: Annotated[GetChat, Depends(get_get_chat)],
) -> ChatResponse:
    """Возвращает диалог пользователя."""
    chat = await use_case(GetChatQuery(actor_id=actor_id, chat_id=ChatId(chat_id)))
    return ChatResponse.from_view(chat)


@router.patch("/{chat_id}", response_model=ChatResponse)
async def rename_chat(
    chat_id: int,
    request: RenameChatRequest,
    actor_id: CurrentUserId,
    use_case: Annotated[RenameChat, Depends(get_rename_chat)],
) -> ChatResponse:
    """Переименовывает диалог пользователя."""
    chat = await use_case(
        RenameChatCommand(
            actor_id=actor_id,
            chat_id=ChatId(chat_id),
            title=request.title,
        )
    )
    return ChatResponse.from_view(chat)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
    chat_id: int,
    actor_id: CurrentUserId,
    use_case: Annotated[DeleteChat, Depends(get_delete_chat)],
) -> Response:
    """Удаляет диалог пользователя вместе с сообщениями."""
    await use_case(DeleteChatCommand(actor_id=actor_id, chat_id=ChatId(chat_id)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
