"""One JSON error format for the whole API."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(
        self, status: int, code: str, message: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


class ProviderQuotaError(AppError):
    def __init__(self) -> None:
        super().__init__(429, "provider_quota", "The AI provider's limit was reached. Try later.")


class ProviderUnavailableError(AppError):
    def __init__(self) -> None:
        super().__init__(503, "provider_unavailable", "The AI provider is unavailable. Try later.")


def unauthorized(message: str = "Not authenticated") -> AppError:
    return AppError(401, "unauthorized", message, {"WWW-Authenticate": "Bearer"})


def not_found(what: str) -> AppError:
    return AppError(404, "not_found", f"{what} not found")


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def log_safe(value: object) -> str:
    """Remove line breaks and control characters so user input cannot forge log lines."""
    return "".join(char if char.isprintable() else " " for char in str(value))[:200]


async def _app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(error_body(exc.code, exc.message), exc.status, exc.headers)


async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(error_body("http_error", str(exc.detail)), exc.status_code, exc.headers)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected input is never echoed: it may be a password.
    details = [
        {"field": ".".join(str(part) for part in error["loc"][1:]), "message": error["msg"]}
        for error in exc.errors()
    ]
    body = error_body("validation_error", "The request is invalid")
    body["error"]["details"] = details
    return JSONResponse(body, 422)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
