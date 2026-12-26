"""Shared FastAPI dependencies: the database, and the signed-in user from the bearer token."""

from typing import Annotated, Any

import asyncpg
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import users
from .errors import AppError
from .mcp_server import db


def pool() -> asyncpg.Pool:
    return db.pool


Db = Annotated[asyncpg.Pool, Depends(pool)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


async def current_user(database: Db, credentials: Credentials) -> dict[str, Any]:
    user = await users.user_for_token(database, credentials.credentials) if credentials else None
    if not user:
        raise AppError("UNAUTHORIZED", "A valid bearer token is required.", 401)
    return user


User = Annotated[dict[str, Any], Depends(current_user)]
