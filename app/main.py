"""FastAPI application factory, lifecycle management, security headers, and UI serving."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db import create_db_engine, init_db, recover_stuck_jobs
from app.errors import ApiError
from app.extractors.base import Extractor
from app.routers import exports, health, jobs, templates
from app.schemas import ErrorDetail
from app.services.retention import cleanup_expired_jobs, retention_loop
from app.storage.base import Storage, get_storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("rx_digitizer")

_APP_DIR = Path(__file__).resolve().parent
_FRONTEND_OUT_DIR = _APP_DIR.parent / "frontend" / "out"
_WEB_TEMPLATES = Jinja2Templates(directory=str(_APP_DIR / "templates"))


def create_app(
    settings_override: Settings | None = None,
    storage_override: Storage | None = None,
    extractor_override: Extractor | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    engine = create_db_engine(settings.db_path)
    storage = storage_override or get_storage(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(engine)
        recovered = recover_stuck_jobs(engine)
        if recovered:
            logger.info("startup_recovered_jobs count=%d", recovered)

        await cleanup_expired_jobs(engine, storage, settings.retention_days)
        retention_task = asyncio.create_task(
            retention_loop(engine, storage, settings.retention_days)
        )
        try:
            yield
        finally:
            retention_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await retention_task

    app = FastAPI(
        title="MediScan",
        version="0.1.0",
        description="Single-user prescription digitization MVP.",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.engine = engine
    app.state.storage = storage
    app.state.extractor_override = extractor_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
            "https://cdn.tailwindcss.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: blob:; "
            "frame-src 'self'; "
            "connect-src 'self';",
        )
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        del request
        body = ErrorDetail(code=exc.code, message=exc.message, job_id=exc.job_id)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        del request
        body = ErrorDetail(
            code="validation_error",
            message="Request validation failed.",
            job_id=None,
        )
        logger.warning("request_validation_failed error_count=%d", len(exc.errors()))
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        del request
        body = ErrorDetail(
            code=f"http_{exc.status_code}",
            message=str(exc.detail) if exc.detail else "Request failed.",
            job_id=None,
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    app.mount("/static", StaticFiles(directory=str(_APP_DIR / "static")), name="static")

    app.include_router(health.router)
    app.include_router(jobs.router)
    app.include_router(exports.router)
    app.include_router(templates.router)

    if _FRONTEND_OUT_DIR.is_dir():
        app.mount(
            "/",
            StaticFiles(directory=str(_FRONTEND_OUT_DIR), html=True),
            name="frontend",
        )
    else:

        @app.get("/", response_class=HTMLResponse, include_in_schema=False)
        async def index(request: Request) -> HTMLResponse:
            return _WEB_TEMPLATES.TemplateResponse(
                request=request,
                name="index.html",
                context={
                    "hosted_backend": settings.is_hosted_backend,
                    "backend_name": settings.backend,
                    "max_upload_mb": settings.max_upload_mb,
                },
            )

    return app


app = create_app()
