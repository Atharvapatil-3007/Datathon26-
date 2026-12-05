"""FastAPI application entrypoint.

Run locally with:

    uvicorn app.main:app --reload --port 8000

The app exposes a versioned API under `/api/v1` and installs a global
exception handler that converts `IngestionError` into a structured JSON
response — the frontend never sees a raw Python traceback.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.ai import router_ai
from app.api.analysis import router_analysis
from app.api.auth import get_optional_user_id, router_auth
from app.api.rate_limit import RateLimitMiddleware
from app.api.chat import router_chat
from app.api.ingestion import router_datasets, router_ingestion
from app.config.settings import get_settings
from app.database.supabase import get_supabase_service
from app.ingestion.exceptions import IngestionError
from app.utils.errors import error_reference, redact
from app.utils.logging import configure_logging, get_logger


configure_logging()
log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Lifespan (replaces deprecated on_event handlers)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    service = get_supabase_service()
    log.info(
        "app_startup",
        app_name=settings.app_name,
        env=settings.app_env,
        version=__version__,
        supabase_configured=settings.supabase_configured,
        local_fallback=service.is_local_fallback,
    )
    yield
    log.info("app_shutdown")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
def _build_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Financial Intelligence & Decision-Support Platform.\n\n"
            "Phase 1 — Data Ingestion: uploads CSV / Excel / JSON / JSONL / "
            "Parquet / SQLite / ZIP, detects format, validates.\n\n"
            "Phase 2 — Automatic Data Understanding: column types, missing / "
            "duplicates / cardinality, statistics, distributions, correlations, "
            "quality score.\n\n"
            "Phase 3 — Financial Intelligence: Self Analysis, "
            "Merger / Partnership Analysis, Competitor & Market Benchmarking.\n\n"
            "Chatbot — Dataset Intelligence Assistant grounded in the uploaded "
            "dataset, its Phase 2 profile and its Phase 3 analysis results."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ---- Rate limiting -----------------------------------------------------
    # Added before CORS so CORS stays the outermost layer and 429 replies
    # still carry the CORS headers the browser needs to read them.
    app.add_middleware(RateLimitMiddleware)

    # ---- CORS --------------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---- Routes -------------------------------------------------------------
    # Every data route requires a signed-in user when Supabase Auth is
    # enabled (see app/api/auth.py). The dependency is cached per request,
    # so routes that also take ``user_id`` don't verify the token twice.
    protected = [Depends(get_optional_user_id)]
    app.include_router(router_auth, prefix="/api/v1")
    app.include_router(router_ingestion, prefix="/api/v1", dependencies=protected)
    app.include_router(router_datasets, prefix="/api/v1", dependencies=protected)
    app.include_router(router_analysis, prefix="/api/v1", dependencies=protected)
    app.include_router(router_chat, prefix="/api/v1", dependencies=protected)
    app.include_router(router_ai, prefix="/api/v1", dependencies=protected)

    # ---- Health -------------------------------------------------------------
    @app.get("/", tags=["meta"])
    async def root():
        return {
            "app": settings.app_name,
            "version": __version__,
            "phases": [
                "1 - Data Ingestion",
                "2 - Data Understanding",
                "3 - Financial Intelligence",
                "Chatbot - Dataset Intelligence Assistant",
            ],
            "docs": "/docs",
        }

    @app.get("/health", tags=["meta"])
    async def health():
        service = get_supabase_service()
        return {
            "status": "ok",
            "supabase_configured": settings.supabase_configured,
            "auth_enabled": settings.auth_enabled,
            "local_fallback": service.is_local_fallback,
        }

    # ---- Exception handlers -------------------------------------------------
    _install_error_handlers(app)

    return app


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(IngestionError)
    async def _ingestion_error_handler(request: Request, exc: IngestionError):
        if exc.http_status >= 500 and not exc.expose_message:
            # Server-side failure: full detail goes to the log only.
            ref = error_reference()
            log.error(
                "server_error",
                reference=ref,
                path=request.url.path,
                code=exc.code,
                status=exc.http_status,
                message=exc.message,
            )
            error = {
                "code": exc.code,
                "message": f"{_PUBLIC_5XX.get(exc.code, _PUBLIC_5XX['default'])} (reference {ref})",
                "details": {"reference": ref},
            }
        else:
            log.warning(
                "ingestion_error",
                path=request.url.path,
                code=exc.code,
                status=exc.http_status,
                message=exc.message,
            )
            error = {"code": exc.code, "message": redact(exc.message)}
            if exc.details:
                error["details"] = _redact_details(exc.details)
        return JSONResponse(
            status_code=exc.http_status,
            content={"success": False, "error": error},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
        # Same envelope as every other error (was FastAPI's bare {"detail": ...}).
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
            content={
                "success": False,
                "error": {
                    "code": _HTTP_CODES.get(exc.status_code, f"HTTP_{exc.status_code}"),
                    "message": redact(detail),
                },
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(request: Request, exc: RequestValidationError):
        log.info("request_validation_error", path=request.url.path)
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "error": {
                    "code": "REQUEST_VALIDATION_ERROR",
                    "message": "Request payload failed validation",
                    "details": exc.errors(),
                },
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        ref = error_reference()
        log.exception("unhandled_exception", reference=ref, path=request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": f"An unexpected error occurred on the server (reference {ref}).",
                    "details": {"reference": ref},
                },
            },
        )


_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "AUTH_REQUIRED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    429: "RATE_LIMITED",
}

_PUBLIC_5XX = {
    "DATABASE_CONNECTION_ERROR": "The database is unavailable right now. Please try again shortly.",
    "STORAGE_UPLOAD_ERROR": "File storage is unavailable right now. Please try again shortly.",
    "INGESTION_ERROR": "The dataset couldn't be processed because of a server error.",
    "default": "Something went wrong on the server.",
}


def _redact_details(value):
    """Redact every string inside an error's ``details`` (dicts / lists)."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: _redact_details(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_details(v) for v in value]
    return value


app = _build_app()


# ---------------------------------------------------------------------------
# Enable `python -m app.main` for quick local dev
# ---------------------------------------------------------------------------
if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_env == "development",
        # Watch only the source: OneDrive & co. touch other files and would
        # trigger spurious restarts ("Backend offline" blips).
        reload_dirs=["app"],
    )
