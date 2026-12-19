"""FastAPI application factory."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.api.routers import api_router
from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import configure_logging, get_logger

configure_logging()
log = get_logger("app")

REQUESTS = Counter("bma_http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("bma_http_request_seconds", "HTTP request latency", ["method", "path"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.sentry_dsn:
        try:  # pragma: no cover - optional dependency wiring
            import sentry_sdk

            sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)
            log.info("sentry_initialised")
        except Exception as exc:
            log.warning("sentry_init_failed", error=str(exc))
    log.info(
        "app_startup",
        product=settings.product_name,
        environment=settings.environment.value,
        data_mode=settings.effective_data_mode.value,
    )
    if settings.effective_data_mode.value != "DEMO":
        try:
            from app.core.database import SessionLocal
            from app.services import news_service

            with SessionLocal() as db:
                written = news_service.ingest_from_provider(db, limit=60)
            log.info("live_news_ingest_complete", written=written)
        except Exception as exc:
            log.warning("live_news_ingest_failed", error=str(exc))
    yield
    log.info("app_shutdown")


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.product_name} API",
        version="0.1.0",
        description=(
            "Indian financial-market intelligence API. "
            f"Data mode: {settings.effective_data_mode.value}. "
            "In DEMO mode all data is sample/fixture data and is never real-time."
        ),
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Data-Mode"],
    )

    @app.middleware("http")
    async def context_and_headers(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled_error", request_id=request_id, path=request.url.path)
            response = JSONResponse(
                status_code=500,
                content={"error": {"code": "internal_error", "message": "Internal server error."}},
            )
        elapsed = time.perf_counter() - start

        # route template keeps cardinality low for metrics
        route = request.scope.get("route")
        path_tmpl = getattr(route, "path", request.url.path)
        REQUESTS.labels(request.method, path_tmpl, response.status_code).inc()
        LATENCY.labels(request.method, path_tmpl).observe(elapsed)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Data-Mode"] = settings.effective_data_mode.value
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
        )
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": exc.errors(),
                }
            },
        )

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> PlainTextResponse:
        if not settings.prometheus_enabled:
            return PlainTextResponse("metrics disabled", status_code=404)
        return PlainTextResponse(generate_latest().decode(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
