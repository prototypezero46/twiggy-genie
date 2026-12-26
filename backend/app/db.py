import json
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
from starlette.types import ASGIApp, Receive, Scope, Send

HERE = Path(__file__).parent
DATA = HERE.parent / "data"
SETUP_LOCK = 72_001


class Database:
    """Holds the pool, which only exists once the app has started."""

    pool: asyncpg.Pool


def clean_url(url: str) -> str:
    """Drop channel_binding, which Neon adds to its URLs and asyncpg does not understand."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def open_pool(url: str) -> asyncpg.Pool:
    if not url:
        raise RuntimeError("DATABASE_URL is not set. See .env.example.")
    # Neon's pooled endpoint does not support cached prepared statements.
    return await asyncpg.create_pool(clean_url(url), min_size=1, max_size=10, statement_cache_size=0, command_timeout=30)


class FreshConnections:
    """Replaces the database connections after a quiet minute.

    Vercel pauses the server between requests. Connections can die during the pause without the server noticing, and the
    next query would wait on a dead one.
    """

    def __init__(self, app: ASGIApp, database: Database):
        self.app = app
        self.database = database
        self.last_request = time.time()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            now = time.time()
            if now - self.last_request > 60:
                await self.database.pool.expire_connections()
            self.last_request = now
        await self.app(scope, receive, send)


async def migrate_and_seed(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock($1)", SETUP_LOCK)
        await conn.execute((HERE / "schema.sql").read_text(encoding="utf-8"))
        if await conn.fetchval("SELECT count(*) FROM restaurants"):
            return
        for table in ("restaurants", "dishes"):
            rows = json.loads((DATA / f"{table}.json").read_text(encoding="utf-8"))
            columns = list(rows[0])
            await conn.copy_records_to_table(
                table, columns=columns, records=[tuple(row[c] for c in columns) for row in rows]
            )
