"""
backend/main.py
───────────────
FastAPI application entrypoint.

Industry-standard features:
  • Lifespan context manager initializing DB tables cleanly
  • Versioned REST API prefix (/api/v1)
  • Request-ID + latency middleware (X-Request-ID, X-Process-Time-Ms)
  • Standardized JSON error handlers (ErrorResponse) — never leaks stack traces or secrets
  • Health (/health) and readiness (/ready) probes
  • CORS configuration from Settings
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from backend.api import contracts, matters, review, workflow
from backend.core.config import get_settings
from backend.core.security import install_log_sanitizer
from backend.db.init_db import init_database
from backend.schemas.api_schemas import ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize relational database and log sanitizer on startup."""
    install_log_sanitizer()
    init_database()
    logger.info("Backend application started; database initialized.")
    yield
    logger.info("Backend application shutting down.")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Evidence-Grounded, Human-Controlled Contract Review & Obligation Management API",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request correlation & timing middleware
    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    # Global standardized error handlers
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        req_id = getattr(request.state, "request_id", None)
        body = ErrorResponse(
            error_code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            request_id=req_id,
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        req_id = getattr(request.state, "request_id", None)
        body = ErrorResponse(
            error_code="VALIDATION_ERROR",
            message="Request validation failed.",
            details=exc.errors(),
            request_id=req_id,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=body.model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        req_id = getattr(request.state, "request_id", None)
        logger.error(f"Unhandled exception [req={req_id}]: {type(exc).__name__}")
        body = ErrorResponse(
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
            request_id=req_id,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body.model_dump(),
        )

    # Health & readiness probes
    @app.get("/health", tags=["System"], summary="Liveness probe")
    def health():
        return {"status": "ok", "version": settings.APP_VERSION}

    @app.get("/ready", tags=["System"], summary="Readiness probe")
    def ready():
        return {"status": "ready"}

    # Versioned API routers
    app.include_router(matters.router, prefix=settings.API_V1_PREFIX)
    app.include_router(contracts.router, prefix=settings.API_V1_PREFIX)
    app.include_router(workflow.router, prefix=settings.API_V1_PREFIX)
    app.include_router(review.router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()

