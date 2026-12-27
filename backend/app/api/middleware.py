"""Pure ASGI middleware: host check, headers, body limit, JSON-only writes."""

import logging

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import error_body, log_safe

logger = logging.getLogger(__name__)
MAX_BODY_BYTES = 64 * 1024
LOGIN_PATH = "/api/v1/auth/login"
DOCS_PATHS = ("/docs", "/redoc")
_STRICT_CSP = "default-src 'none'; frame-ancestors 'none'"
_DOCS_CSP = (
    "default-src 'none'; frame-ancestors 'none'; connect-src 'self';"
    " script-src 'unsafe-inline' https://cdn.jsdelivr.net; worker-src blob:;"
    " style-src 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com;"
    " font-src https://fonts.gstatic.com;"
    " img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly"
)


class SecurityMiddleware:
    """Outermost layer, so every response carries the headers, including errors."""

    def __init__(self, app: ASGIApp, allowed_hosts: list[str], production: bool) -> None:
        self._app = app
        self._hosts = {host.casefold() for host in allowed_hosts}
        self._production = production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                self._add_headers(MutableHeaders(scope=message), scope["path"])
            await send(message)

        host = Headers(scope=scope).get("host", "").rsplit(":", 1)[0].casefold()
        if host not in self._hosts:
            response = JSONResponse(error_body("bad_host", "Invalid host header"), 400)
            await response(scope, receive, send_with_headers)
            return
        try:
            await self._app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("unhandled error on %s %s", scope["method"], log_safe(scope["path"]))
            if started:
                raise
            response = JSONResponse(error_body("internal_error", "Something went wrong"), 500)
            await response(scope, receive, send_with_headers)

    def _add_headers(self, headers: MutableHeaders, path: str) -> None:
        is_docs = path.startswith(DOCS_PATHS)
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "no-referrer"
        headers["Content-Security-Policy"] = _DOCS_CSP if is_docs else _STRICT_CSP
        if path.startswith(("/api/v1/auth", "/api/v1/conversations")):
            headers["Cache-Control"] = "no-store"
        if self._production:
            headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


class RequestGuardMiddleware:
    """Reject oversized bodies and non-JSON writes before any handler runs."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            await self._app(scope, receive, send)
            return
        content_type = Headers(scope=scope).get("content-type", "").split(";")[0].strip().lower()
        if not _type_allowed(scope["method"], scope["path"], content_type):
            body = error_body("unsupported_media_type", "Send application/json")
            await JSONResponse(body, 415)(scope, receive, send)
            return
        payload = await _read_limited(receive)
        if payload is None:
            body = error_body("body_too_large", "The request body is larger than 64 KB")
            await JSONResponse(body, 413)(scope, receive, send)
            return
        await self._app(scope, _replay(payload, receive), send)


def _type_allowed(method: str, path: str, content_type: str) -> bool:
    if path == LOGIN_PATH:
        return content_type == "application/x-www-form-urlencoded"
    if method == "DELETE" and not content_type:
        return True
    return content_type == "application/json"


async def _read_limited(receive: Receive) -> bytes | None:
    body = b""
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return body
        body += message.get("body", b"")
        if len(body) > MAX_BODY_BYTES:
            return None
        if not message.get("more_body", False):
            return body


def _replay(body: bytes, receive: Receive) -> Receive:
    sent = False

    async def replayed() -> Message:
        nonlocal sent
        if sent:
            return await receive()
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    return replayed
