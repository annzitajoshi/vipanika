from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, get_logger
from app.db.base import Base
from app.db.session import engine
import app.models  # noqa: F401
from app.jobs.scheduler import start_scheduler, stop_scheduler


settings = get_settings()
configure_logging("DEBUG" if settings.debug else "INFO")
logger = get_logger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema exists for zero-setup dev runs; production uses `alembic upgrade head`.
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)
    if settings.enable_scheduler:
        start_scheduler()
    logger.info("Application started", extra={"extra_fields": {"env": settings.app_env}})
    yield
    stop_scheduler()
    logger.info("Application stopped")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Workstream 3 backend for the MSME Business Digital Twin. "
        "Provides multi-tenant auth, master data, append-only inventory ledger, "
        "CSV import validation pipeline, analytics reconciliation, demand forecasting, "
        "recommendation engine, pure-function what-if simulator, credit book tracker, "
        "festival planner, weekly reports, and a read-only typed-tool AI Business Copilot."
    ),
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.error_code,
            "message": exc.message,
            "details": exc.details,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "internal_server_error",
            "message": "An unexpected error occurred.",
            "details": str(exc) if settings.debug else None,
        },
    )


@app.get("/health", tags=["System"])
def health_check() -> dict:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": "1.0.0",
        "environment": settings.app_env,
    }


app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
