"""FastAPI application entry point."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, correlation_id_var


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.is_production:
        if "replace-with" in settings.app_secret_key or len(settings.app_secret_key) < 32:
            raise RuntimeError("APP_SECRET_KEY must be a strong random secret (>=32 chars) in production.")
        if settings.enable_demo_mode:
            raise RuntimeError("ENABLE_DEMO_MODE must be false in production.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CodeMind API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url, "http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_correlation_id_and_security_headers(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if request.url.path.startswith("/api/v1/auth") or request.url.path.startswith("/api/v1/github"):
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            correlation_id_var.reset(token)

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
