"""Registration, login and refresh-token rotation."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.auth import security
from app.config import Settings
from app.db.app_db import AppDatabase, EmailTakenError, User
from app.errors import AppError, unauthorized


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


def normalize_email(email: str) -> str:
    return email.strip().casefold()


class AuthService:
    def __init__(self, db: AppDatabase, settings: Settings) -> None:
        self._db = db
        self._secret = settings.jwt_secret.get_secret_value()
        self._access_minutes = settings.access_token_minutes
        self._refresh_days = settings.refresh_token_days

    async def register(self, email: str, password: str) -> User:
        password_hash = await asyncio.to_thread(security.hash_password, password)
        try:
            return await self._db.create_user(normalize_email(email), password_hash)
        except EmailTakenError as exc:
            raise AppError(409, "email_taken", "This email is already registered") from exc

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self._db.user_by_email(normalize_email(email))
        stored = user.password_hash if user else None
        valid = await asyncio.to_thread(security.verify_password, password, stored)
        if not user or not valid or not user.is_active:
            raise unauthorized("Incorrect email or password")
        return await self._issue(user.id)

    async def refresh(self, token: str) -> TokenPair:
        stored = await self._db.refresh_token(security.hash_token(token))
        if stored is None:
            raise unauthorized("Invalid refresh token")
        user = await self._db.user_by_id(stored.user_id)
        expired = datetime.fromisoformat(stored.expires_at) <= datetime.now(UTC)
        if not stored.revoked_at and (expired or not user or not user.is_active):
            raise unauthorized("Invalid refresh token")
        successor = security.new_refresh_token()
        # A used token presented again means it was stolen or replayed.
        if stored.revoked_at or not await self._db.rotate_refresh_token(
            stored, security.hash_token(successor), self._refresh_expiry()
        ):
            await self._db.revoke_family(stored.family_id)
            raise unauthorized("Invalid refresh token")
        return self._pair(stored.user_id, successor)

    async def logout(self, user_id: str, token: str) -> None:
        stored = await self._db.refresh_token(security.hash_token(token))
        if stored and stored.user_id == user_id:
            await self._db.revoke_family(stored.family_id)

    async def authenticate(self, access_token: str) -> User:
        user_id = security.read_access_token(access_token, self._secret)
        user = await self._db.user_by_id(user_id) if user_id else None
        if not user or not user.is_active:
            raise unauthorized()
        return user

    async def _issue(self, user_id: str) -> TokenPair:
        refresh = security.new_refresh_token()
        await self._db.add_refresh_token(
            user_id, security.hash_token(refresh), str(uuid.uuid4()), self._refresh_expiry()
        )
        return self._pair(user_id, refresh)

    def _refresh_expiry(self) -> str:
        return (datetime.now(UTC) + timedelta(days=self._refresh_days)).isoformat()

    def _pair(self, user_id: str, refresh: str) -> TokenPair:
        access = security.create_access_token(user_id, self._secret, self._access_minutes)
        return TokenPair(access, refresh, self._access_minutes * 60)
