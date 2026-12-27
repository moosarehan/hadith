import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, OwnedConversation, ServicesDep
from app.api.schemas import AnswerOut, MessageIn

router = APIRouter(prefix="/conversations", tags=["chat"])


def sse_event(name: str, data: object) -> str:
    """json.dumps escapes line breaks, so text can never start a forged event."""
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"


@router.post("/{conversation_id}/messages")
async def send_message(
    body: MessageIn, conversation: OwnedConversation, user: CurrentUser, services: ServicesDep
) -> AnswerOut:
    services.chat_limiter.check(user.id)
    answer = await services.chat.answer(conversation.id, body.message)
    await services.db.touch_conversation(conversation.id, user.id)
    return answer


@router.post("/{conversation_id}/messages/stream")
async def stream_message(
    body: MessageIn, conversation: OwnedConversation, user: CurrentUser, services: ServicesDep
) -> StreamingResponse:
    """POST with an Authorization header: call it with fetch, not EventSource."""
    services.chat_limiter.check(user.id)
    # Awaited before the response starts, so a busy conversation is a normal 409.
    events = await services.chat.stream(conversation.id, body.message)
    await services.db.touch_conversation(conversation.id, user.id)

    async def encoded() -> AsyncIterator[str]:
        async for name, data in events:
            yield sse_event(name, data)

    return StreamingResponse(
        encoded(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )
