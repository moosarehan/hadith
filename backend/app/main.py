"""Application factory. Run with: uvicorn app.main:create_app --factory"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, chat, conversations, hadiths, health
from app.api.deps import Services
from app.api.middleware import RequestGuardMiddleware, SecurityMiddleware
from app.config import Settings, get_settings
from app.errors import install_error_handlers

ServicesFactory = Callable[[Settings], AbstractAsyncContextManager[Services]]


def create_app(
    settings: Settings | None = None, services_factory: ServicesFactory | None = None
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx logs full request URLs at INFO; keep provider traffic out of the logs.
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    settings = settings or get_settings()
    settings.require_server_secrets()
    if services_factory is None:
        from app.runtime import open_services

        services_factory = open_services

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with services_factory(settings) as services:
            app.state.services = services
            yield

    production = settings.app_env == "production"
    app = FastAPI(
        title="Hadith Lens",
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    install_error_handlers(app)
    # Added last means outermost: security headers wrap CORS, which wraps the guard.
    app.add_middleware(RequestGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(
        SecurityMiddleware, allowed_hosts=settings.allowed_hosts, production=production
    )
    for module in (auth, conversations, chat, hadiths, health):
        app.include_router(module.router, prefix="/api/v1")
    return app
