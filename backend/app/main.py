from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.topics import router as topics_router
from app.core.config import get_settings
from app.core.database import DatabaseUnavailable, database
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await database.connect()
    except Exception:
        logger.exception("Unable to connect to Supabase PostgreSQL")
        raise
    yield
    await database.close()


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Hindi AI Teacher MVP API",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(DatabaseUnavailable)
async def database_unavailable_handler(_: Request, exc: DatabaseUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Report real dependency state, not a static string."""
    database_status = "unconfigured"
    if database.pool is not None:
        try:
            async with database.pool.acquire() as connection:
                await connection.fetchval("SELECT 1")
            database_status = "up"
        except Exception:  # noqa: BLE001 - health must always respond
            logger.exception("Health check database probe failed")
            database_status = "down"
    status = "ok" if database_status in {"unconfigured", "up"} else "degraded"
    return {"status": status, "service": settings.app_name, "database": database_status}


app.include_router(topics_router)
