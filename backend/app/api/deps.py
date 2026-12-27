"""Shared dependencies: services, the current user and owned conversations."""

from dataclasses import dataclass
from typing import Annotated, Protocol
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer

from app.api.schemas import AnswerOut, HistoryItem
from app.auth.rate_limit import SlidingWindowLimiter
from app.auth.service import AuthService
from app.config import Settings
from app.db.app_db import AppDatabase, Conversation, User
from app.db.hadith_store import HadithStore
from app.errors import not_found, unauthorized


class Chat(Protocol):
    async def answer(self, conversation_id: str, message: str) -> AnswerOut: ...

    async def stream(
        self, conversation_id: str, message: str
    ) -> AsyncIterator[tuple[str, object]]: ...

    async def history(self, conversation_id: str) -> list[HistoryItem]: ...

    async def delete(self, conversation_id: str) -> None: ...


@dataclass
class Services:
    settings: Settings
    db: AppDatabase
    auth: AuthService
    store: HadithStore
    chat: Chat
    readiness: Callable[[], Awaitable[dict]]
    auth_limiter: SlidingWindowLimiter
    chat_limiter: SlidingWindowLimiter
    # Called when a user is there and may ask something soon.
    wake: Callable[[], None] = lambda: None


def get_services(request: Request) -> Services:
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]
_bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def current_user(
    services: ServicesDep, token: Annotated[str | None, Depends(_bearer)]
) -> User:
    if not token:
        raise unauthorized()
    return await services.auth.authenticate(token)


CurrentUser = Annotated[User, Depends(current_user)]


async def owned_conversation(
    conversation_id: UUID, user: CurrentUser, services: ServicesDep
) -> Conversation:
    """Someone else's conversation looks exactly like a missing one."""
    conversation = await services.db.conversation(str(conversation_id), user.id)
    if conversation is None:
        raise not_found("Conversation")
    return conversation


OwnedConversation = Annotated[Conversation, Depends(owned_conversation)]


def limit_auth_by_ip(request: Request, services: ServicesDep) -> None:
    services.auth_limiter.check(request.client.host if request.client else "unknown")
