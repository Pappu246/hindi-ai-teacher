import json
import logging
from collections.abc import AsyncIterator

import asyncpg

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def _configure_connection(connection: asyncpg.Connection) -> None:
    # asyncpg returns JSON/JSONB as strings unless codecs are registered.
    await connection.set_type_codec("json", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await connection.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


class DatabaseUnavailable(RuntimeError):
    """Raised when the PostgreSQL connection is not configured or available."""


def db_ssl_mode() -> str:
    """TLS mode for Postgres connections; defaults to full certificate+host validation."""
    mode = (get_settings().supabase_db_ssl_mode or "verify-full").strip().lower()
    return mode if mode in {"require", "verify-ca", "verify-full"} else "verify-full"


class Database:
    def __init__(self) -> None:
        self.pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        database_url = get_settings().supabase_db_url
        if not database_url:
            logger.warning("SUPABASE_DB_URL is not configured; database routes are unavailable")
            return
        self.pool = await asyncpg.create_pool(
            dsn=database_url,
            min_size=1,
            max_size=10,
            command_timeout=15,
            ssl=db_ssl_mode(),
            init=_configure_connection,
        )
        logger.info("Connected to Supabase PostgreSQL")

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None
            logger.info("Closed Supabase PostgreSQL pool")

    def require_pool(self) -> asyncpg.Pool:
        if self.pool is None:
            raise DatabaseUnavailable("Database is not configured or connection is unavailable")
        return self.pool


database = Database()


async def get_db_pool() -> AsyncIterator[asyncpg.Pool]:
    yield database.require_pool()
