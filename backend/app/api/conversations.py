from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, OwnedConversation, ServicesDep
from app.api.schemas import (
    ConversationDetail,
    ConversationIn,
    ConversationOut,
    ConversationPage,
    RenameIn,
)
from app.errors import not_found

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(
    user: CurrentUser,
    services: ServicesDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationPage:
    services.wake()
    rows = await services.db.conversations(user.id, limit, offset)
    total = await services.db.count_conversations(user.id)
    items = [ConversationOut(**asdict(row)) for row in rows]
    return ConversationPage(items=items, total=total, limit=limit, offset=offset)


@router.post("", status_code=201)
async def create_conversation(
    body: ConversationIn, user: CurrentUser, services: ServicesDep
) -> ConversationOut:
    return ConversationOut(**asdict(await services.db.create_conversation(user.id, body.title)))


@router.get("/{conversation_id}")
async def get_conversation(
    conversation: OwnedConversation, services: ServicesDep
) -> ConversationDetail:
    messages = await services.chat.history(conversation.id)
    return ConversationDetail(**asdict(conversation), messages=messages)


@router.patch("/{conversation_id}")
async def rename_conversation(
    body: RenameIn, conversation: OwnedConversation, user: CurrentUser, services: ServicesDep
) -> ConversationOut:
    if not await services.db.rename_conversation(conversation.id, user.id, body.title):
        raise not_found("Conversation")
    renamed = await services.db.conversation(conversation.id, user.id)
    if renamed is None:
        raise not_found("Conversation")
    return ConversationOut(**asdict(renamed))


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation: OwnedConversation, user: CurrentUser, services: ServicesDep
) -> None:
    # The thread goes first: if that fails, the row remains and the user can retry.
    await services.chat.delete(conversation.id)
    await services.db.delete_conversation(conversation.id, user.id)
