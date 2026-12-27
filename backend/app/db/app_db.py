"""Users, refresh tokens and conversations."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS refresh_tokens (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  family_id TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_refresh_family ON refresh_tokens(family_id);
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id, updated_at);
"""


def now_text() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class User:
    id: str
    email: str
    password_hash: str
    is_active: bool
    created_at: str


@dataclass(frozen=True)
class RefreshToken:
    id: str
    user_id: str
    family_id: str
    expires_at: str
    revoked_at: str | None


@dataclass(frozen=True)
class Conversation:
    id: str
    title: str
    created_at: str
    updated_at: str


class EmailTakenError(Exception):
    pass


class AppDatabase:
    """One shared connection. Writes are serialized so commits never interleave."""

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db
        self._write_lock = asyncio.Lock()

    @classmethod
    @asynccontextmanager
    async def open(cls, path: Path) -> AsyncIterator["AppDatabase"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA foreign_keys=ON")
            await db.executescript(SCHEMA)
            yield cls(db)

    async def _write(self, sql: str, values: tuple) -> int:
        async with self._write_lock:
            try:
                cursor = await self._db.execute(sql, values)
                await self._db.commit()
            except BaseException:
                await self._db.rollback()
                raise
            return cursor.rowcount

    async def _one(self, sql: str, values: tuple) -> aiosqlite.Row | None:
        async with self._db.execute(sql, values) as cursor:
            return await cursor.fetchone()

    async def create_user(self, email: str, password_hash: str) -> User:
        user = User(str(uuid.uuid4()), email, password_hash, True, now_text())
        try:
            await self._write(
                "INSERT INTO users VALUES (?,?,?,?,?)",
                (user.id, user.email, user.password_hash, 1, user.created_at),
            )
        except aiosqlite.IntegrityError as exc:
            raise EmailTakenError from exc
        return user

    async def user_by_email(self, email: str) -> User | None:
        row = await self._one("SELECT * FROM users WHERE email = ?", (email,))
        return _user(row)

    async def user_by_id(self, user_id: str) -> User | None:
        return _user(await self._one("SELECT * FROM users WHERE id = ?", (user_id,)))

    async def add_refresh_token(
        self, user_id: str, token_hash: str, family_id: str, expires_at: str
    ) -> None:
        await self._write(
            "INSERT INTO refresh_tokens VALUES (?,?,?,?,?,NULL)",
            (str(uuid.uuid4()), user_id, token_hash, family_id, expires_at),
        )

    async def refresh_token(self, token_hash: str) -> RefreshToken | None:
        row = await self._one(
            "SELECT id, user_id, family_id, expires_at, revoked_at"
            " FROM refresh_tokens WHERE token_hash = ?",
            (token_hash,),
        )
        return RefreshToken(**dict(row)) if row else None

    async def rotate_refresh_token(self, used: RefreshToken, token_hash: str, expires_at: str) -> bool:
        """Replace a token by its successor in one transaction. False if it was already used.

        In two steps, a replay could revoke the family just before the successor is stored,
        and the successor would survive.
        """
        async with self._write_lock:
            try:
                cursor = await self._db.execute(
                    "UPDATE refresh_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                    (now_text(), used.id),
                )
                if cursor.rowcount == 1:
                    await self._db.execute(
                        "INSERT INTO refresh_tokens VALUES (?,?,?,?,?,NULL)",
                        (str(uuid.uuid4()), used.user_id, token_hash, used.family_id, expires_at),
                    )
                await self._db.commit()
            except BaseException:
                await self._db.rollback()
                raise
            return cursor.rowcount == 1

    async def revoke_family(self, family_id: str) -> None:
        await self._write(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
            (now_text(), family_id),
        )

    async def create_conversation(self, user_id: str, title: str) -> Conversation:
        now = now_text()
        conversation = Conversation(str(uuid.uuid4()), title, now, now)
        await self._write(
            "INSERT INTO conversations VALUES (?,?,?,?,?)",
            (conversation.id, user_id, title, now, now),
        )
        return conversation

    async def conversations(self, user_id: str, limit: int, offset: int) -> list[Conversation]:
        sql = (
            "SELECT id, title, created_at, updated_at FROM conversations"
            " WHERE user_id = ? ORDER BY updated_at DESC, id LIMIT ? OFFSET ?"
        )
        async with self._db.execute(sql, (user_id, limit, offset)) as cursor:
            return [Conversation(**dict(row)) for row in await cursor.fetchall()]

    async def count_conversations(self, user_id: str) -> int:
        row = await self._one("SELECT COUNT(*) FROM conversations WHERE user_id = ?", (user_id,))
        return row[0]

    async def conversation(self, conversation_id: str, user_id: str) -> Conversation | None:
        row = await self._one(
            "SELECT id, title, created_at, updated_at FROM conversations"
            " WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        return Conversation(**dict(row)) if row else None

    async def rename_conversation(self, conversation_id: str, user_id: str, title: str) -> bool:
        changed = await self._write(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (title, now_text(), conversation_id, user_id),
        )
        return changed == 1

    async def touch_conversation(self, conversation_id: str, user_id: str) -> None:
        await self._write(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?",
            (now_text(), conversation_id, user_id),
        )

    async def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        changed = await self._write(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user_id)
        )
        return changed == 1


def _user(row: aiosqlite.Row | None) -> User | None:
    if row is None:
        return None
    return User(
        row["id"], row["email"], row["password_hash"], bool(row["is_active"]), row["created_at"]
    )
