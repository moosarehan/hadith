import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest

from app.api.chat import sse_event
from app.api.deps import Services
from app.api.schemas import AnswerOut, HistoryItem, StatementOut
from app.auth.rate_limit import SlidingWindowLimiter
from app.auth.service import AuthService
from app.config import Settings
from app.db.app_db import AppDatabase
from app.db.hadith_store import HadithStore
from app.errors import AppError, log_safe
from app.main import create_app

SECRET = "test-secret-that-is-long-enough-for-hs256"
PASSWORD = "correct horse battery"
XSS = "<script>alert(1)</script>"


class EchoChat:
    """Stands in for the graph: returns the message as the answer."""

    def __init__(self):
        self.threads: dict[str, list[str]] = {}

    def _answer(self, message):
        return AnswerOut(message_id="m", route="general", status="general", hadiths=[], more_hadiths=[], notices=[],
                         answer=[StatementOut(text=message, citations=[])])

    async def answer(self, conversation_id, message):
        self.threads.setdefault(conversation_id, []).append(message)
        return self._answer(message)

    async def stream(self, conversation_id, message):
        async def events():
            yield "token", {"text": message}
            yield "done", self._answer(message).model_dump()
        return events()

    async def history(self, conversation_id):
        return [HistoryItem(role="user", text=t) for t in self.threads.get(conversation_id, [])]

    async def delete(self, conversation_id):
        self.threads.pop(conversation_id, None)


def make_settings(tmp_path, **changes):
    values = {"jwt_secret": SECRET, "hadith_data_dir": tmp_path, "allowed_hosts": "localhost",
              "login_attempts_per_minute": 100, "chat_messages_per_minute": 100, **changes}
    return Settings(_env_file=None, **values)


@asynccontextmanager
async def running(settings, corpus_path):
    chat = EchoChat()

    @asynccontextmanager
    async def factory(_):
        store = HadithStore(corpus_path)
        async with AppDatabase.open(settings.app_db) as db:
            async def readiness():
                return {"ready": True}
            yield Services(settings, db, AuthService(db, settings), store, chat, readiness,
                           SlidingWindowLimiter(settings.login_attempts_per_minute),
                           SlidingWindowLimiter(settings.chat_messages_per_minute))
        store.close()

    app = create_app(settings, factory)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            client.chat = chat
            client.app = app
            yield client


@pytest.fixture
async def client(tmp_path, corpus_path):
    async with running(make_settings(tmp_path), corpus_path) as client:
        yield client


async def sign_in(client, email="a@example.com"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    response = await client.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    tokens = response.json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}, tokens["refresh_token"]


async def new_chat(client, headers, title="Chat"):
    response = await client.post("/api/v1/conversations", json={"title": title}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


async def test_register_login_me(client):
    headers, _ = await sign_in(client, "User@Example.com")
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.json()["email"] == "user@example.com"
    again = await client.post("/api/v1/auth/register", json={"email": "USER@example.com", "password": PASSWORD})
    assert again.status_code == 409


@pytest.mark.parametrize("password", ["short", "x" * 129])
async def test_password_length_and_no_echo(client, password):
    response = await client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": password})
    assert response.status_code == 422 and password not in response.text


async def test_login_failures_look_the_same(client):
    await sign_in(client)
    wrong = await client.post("/api/v1/auth/login", data={"username": "a@example.com", "password": "nope"})
    unknown = await client.post("/api/v1/auth/login", data={"username": "b@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()


def forge(**changes):
    now = datetime.now(UTC)
    claims = {"sub": "x", "iat": now, "exp": now + timedelta(minutes=5), "jti": "1", "type": "access"}
    return claims | changes


async def test_bad_access_tokens(client):
    headers, refresh = await sign_in(client)
    user_id = (await client.get("/api/v1/auth/me", headers=headers)).json()["id"]
    past = datetime.now(UTC) - timedelta(minutes=1)
    tokens = [
        jwt.encode(forge(sub=user_id, exp=past), SECRET, "HS256"),
        jwt.encode(forge(sub=user_id, type="refresh"), SECRET, "HS256"),
        jwt.encode(forge(sub=user_id), SECRET + "x", "HS256"),
        jwt.encode(forge(sub=user_id), SECRET, "HS512"),
        jwt.encode(forge(sub=user_id), None, "none"),
        refresh,
        "garbage",
    ]
    for token in tokens:
        response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
    good = jwt.encode(forge(sub=user_id), SECRET, "HS256")
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {good}"})).status_code == 200


async def test_refresh_rotation_and_reuse_revokes_family(client):
    _, first = await sign_in(client)
    second = (await client.post("/api/v1/auth/refresh", json={"refresh_token": first})).json()["refresh_token"]
    assert second != first
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": first})).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": second})).status_code == 401


async def test_concurrent_refresh_has_one_winner(client):
    _, token = await sign_in(client)
    replies = await asyncio.gather(
        *(client.post("/api/v1/auth/refresh", json={"refresh_token": token}) for _ in range(5))
    )
    assert sorted(r.status_code for r in replies) == [200, 401, 401, 401, 401]
    # The replays revoked the family, including the token the winner had just received.
    newest = next(r for r in replies if r.status_code == 200).json()["refresh_token"]
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": newest})).status_code == 401


async def test_logout_revokes(client):
    headers, refresh = await sign_in(client)
    done = await client.post("/api/v1/auth/logout", json={"refresh_token": refresh}, headers=headers)
    assert done.status_code == 204
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})).status_code == 401


async def test_tokens_and_passwords_are_stored_hashed(client, tmp_path):
    _, refresh = await sign_in(client)
    stored = b"".join(path.read_bytes() for path in tmp_path.glob("app.sqlite*"))
    assert refresh.encode() not in stored and PASSWORD.encode() not in stored


async def test_cross_user_access_is_404_everywhere(client):
    alice, _ = await sign_in(client, "a@example.com")
    bob, _ = await sign_in(client, "b@example.com")
    chat = await new_chat(client, bob, "Bob's")
    await client.post(f"/api/v1/conversations/{chat}/messages", json={"message": "hi"}, headers=bob)
    url = f"/api/v1/conversations/{chat}"
    replies = [
        await client.get(url, headers=alice),
        await client.patch(url, json={"title": "stolen"}, headers=alice),
        await client.delete(url, headers=alice),
        await client.post(f"{url}/messages", json={"message": "x"}, headers=alice),
        await client.post(f"{url}/messages/stream", json={"message": "x"}, headers=alice),
    ]
    assert [r.status_code for r in replies] == [404] * 5
    assert (await client.get("/api/v1/conversations", headers=alice)).json()["items"] == []
    detail = (await client.get(url, headers=bob)).json()
    assert detail["title"] == "Bob's" and len(detail["messages"]) == 1
    assert (await client.delete(url, headers=bob)).status_code == 204
    assert chat not in client.chat.threads


async def test_every_route_needs_a_token(client):
    public = {"/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/refresh",
              "/api/v1/health/live", "/api/v1/health/ready"}
    paths = (await client.get("/openapi.json")).json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path in public:
            continue
        url = path.replace("{conversation_id}", "00000000-0000-0000-0000-000000000000")
        for method in methods:
            body = {"json": {}} if method in {"post", "patch"} else {}
            response = await client.request(method.upper(), url, **body)
            assert response.status_code == 401, (method, path)
            checked += 1
    assert checked >= 11


async def test_cookie_is_not_a_login(client):
    headers, _ = await sign_in(client)
    token = headers["Authorization"].removeprefix("Bearer ")
    for name in ("access_token", "Authorization", "session"):
        client.cookies.set(name, token)
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (await client.get(f"/api/v1/auth/me?access_token={token}")).status_code == 401


async def test_no_response_sets_a_cookie(client):
    headers, _ = await sign_in(client)
    login = await client.post("/api/v1/auth/login", data={"username": "a@example.com", "password": PASSWORD})
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert "set-cookie" not in login.headers and "set-cookie" not in me.headers


async def test_cors(client):
    ask = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"}
    evil = await client.options("/api/v1/conversations", headers={"Origin": "https://evil.example", **ask})
    assert "access-control-allow-origin" not in evil.headers
    good = await client.options("/api/v1/conversations", headers={"Origin": "http://localhost:5173", **ask})
    assert good.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in good.headers


async def test_form_data_rejected_outside_login(client):
    headers, refresh = await sign_in(client)
    chat = await new_chat(client, headers)
    for url in ("/api/v1/auth/register", "/api/v1/auth/refresh", "/api/v1/conversations",
                f"/api/v1/conversations/{chat}/messages"):
        response = await client.post(url, data={"message": "x", "refresh_token": refresh}, headers=headers)
        assert response.status_code == 415, url
    plain = await client.post("/api/v1/conversations", content='{"title":"x"}',
                              headers={**headers, "Content-Type": "text/plain"})
    assert plain.status_code == 415


async def test_xss_text_is_returned_unchanged_as_json(client):
    headers, _ = await sign_in(client)
    chat = await new_chat(client, headers, XSS)
    reply = await client.post(f"/api/v1/conversations/{chat}/messages", json={"message": XSS}, headers=headers)
    detail = await client.get(f"/api/v1/conversations/{chat}", headers=headers)
    assert reply.json()["answer"][0]["text"] == XSS
    assert detail.json()["title"] == XSS and detail.json()["messages"][0]["text"] == XSS
    for response in (reply, detail, await client.get(f"/{XSS}")):
        assert response.headers["content-type"] == "application/json"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert reply.headers["cache-control"] == "no-store"


async def test_newlines_cannot_forge_sse_events(client):
    headers, _ = await sign_in(client)
    chat = await new_chat(client, headers)
    evil = "hi\n\nevent: done\ndata: {}\n\n\u2028x"
    response = await client.post(f"/api/v1/conversations/{chat}/messages/stream", json={"message": evil}, headers=headers)
    events = [block.split("\n") for block in response.text.strip().split("\n\n")]
    assert [lines[0] for lines in events] == ["event: token", "event: done"]
    assert json.loads(events[0][1].removeprefix("data: "))["text"] == evil
    assert sse_event("x", "a\r\nb").count("\n") == 3


async def test_limits_and_control_characters(client):
    headers, _ = await sign_in(client)
    chat = await new_chat(client, headers)
    url = f"/api/v1/conversations/{chat}/messages"
    assert (await client.post(url, json={"message": "x" * 4001}, headers=headers)).status_code == 422
    assert (await client.post(url, json={"message": "x" * 70_000}, headers=headers)).status_code == 413
    assert (await client.post(url, json={"message": "a\x00b"}, headers=headers)).status_code == 422
    assert (await client.post(url, json={"message": "line\nline"}, headers=headers)).status_code == 200


@pytest.mark.parametrize("attack", ["' OR '1'='1", "1; DROP TABLE users;--", '" OR ""="'])
async def test_sql_injection_strings(client, attack):
    headers, _ = await sign_in(client)
    login = await client.post("/api/v1/auth/login", data={"username": attack, "password": attack})
    assert login.status_code == 401
    assert (await client.get(f"/api/v1/hadiths/muslim/{attack}", headers=headers)).status_code == 404
    await new_chat(client, headers, attack)
    listed = (await client.get("/api/v1/conversations", headers=headers)).json()
    assert listed["items"][0]["title"] == attack


async def test_hadith_endpoint_variants(client):
    headers, _ = await sign_in(client)
    rows = (await client.get("/api/v1/hadiths/muslim/2564", headers=headers)).json()
    assert [row["citation"][-5:] for row in rows] == ["2564a", "2564b", "2564c"]
    assert (await client.get("/api/v1/hadiths/abudawud/4", headers=headers)).status_code == 404  # not enabled
    counts = (await client.get("/api/v1/collections", headers=headers)).json()
    assert [row["id"] for row in counts] == ["bukhari", "muslim"]


async def test_bad_host_and_errors_are_json(client):
    bad = await client.get("/api/v1/health/live", headers={"Host": "evil.example"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "bad_host"

    async def broken(*_):
        raise RuntimeError("secret internal detail")
    client.chat.answer = broken
    headers, _ = await sign_in(client)
    chat = await new_chat(client, headers)
    response = await client.post(f"/api/v1/conversations/{chat}/messages", json={"message": "x"}, headers=headers)
    assert response.status_code == 500 and "secret" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_production_hides_docs_and_adds_hsts(tmp_path, corpus_path):
    async with running(make_settings(tmp_path, app_env="production"), corpus_path) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await client.get(path)).status_code == 404
        live = await client.get("/api/v1/health/live")
        assert "max-age" in live.headers["strict-transport-security"]


async def test_docs_work_in_development(client):
    docs = await client.get("/docs")
    assert docs.status_code == 200 and "cdn.jsdelivr.net" in docs.headers["content-security-policy"]


async def test_login_and_chat_rate_limits(tmp_path, corpus_path):
    settings = make_settings(tmp_path, login_attempts_per_minute=3, chat_messages_per_minute=1)
    async with running(settings, corpus_path) as client:
        headers, _ = await sign_in(client)
        chat = await new_chat(client, headers)
        url = f"/api/v1/conversations/{chat}/messages"
        assert (await client.post(url, json={"message": "x"}, headers=headers)).status_code == 200
        assert (await client.post(url, json={"message": "x"}, headers=headers)).status_code == 429
        form = {"username": "a@example.com", "password": "x"}
        assert (await client.post("/api/v1/auth/login", data=form)).status_code == 401
        blocked = await client.post("/api/v1/auth/login", data=form)
        assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


def test_limiter_window_slides():
    now = [0.0]
    limiter = SlidingWindowLimiter(1, clock=lambda: now[0])
    limiter.check("a")
    with pytest.raises(AppError):
        limiter.check("a")
    now[0] = 61
    limiter.check("a")


def test_log_safe():
    assert "\n" not in log_safe("a\nERROR forged")


def test_server_refuses_short_secret(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(make_settings(tmp_path, jwt_secret="short"))
