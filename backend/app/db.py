import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

HERE = Path(__file__).parent
DATA = HERE.parent / "data"
SETUP_LOCK = 72_001


def clean_url(url: str) -> str:
    """Drop channel_binding, which Neon adds to its URLs and asyncpg does not understand."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def open_pool(url: str) -> asyncpg.Pool:
    if not url:
        raise RuntimeError("DATABASE_URL is not set. See .env.example.")
    # Neon's pooled endpoint does not support cached prepared statements.
    return await asyncpg.create_pool(clean_url(url), min_size=1, max_size=10, statement_cache_size=0)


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
