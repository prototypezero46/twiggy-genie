"""The chat endpoints that the website and the eval script call."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from ..auth import Credentials, Db, User
from ..config import settings
from ..errors import AppError
from ..models import SearchResult
from . import history
from .agent import gemini, run_turn
from .choice import dish_options

router = APIRouter(prefix="/api")
_busy: set[str] = set()
_running: set[asyncio.Task[None]] = set()


class ChatMessage(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True), Field(min_length=1, max_length=1000)]
    # The website makes up a new id when the user starts a new chat. It only has to be unique for that one user.
    chat_id: Annotated[str, Field(pattern=r"^[\w-]{1,64}$")] = history.FIRST_CHAT
    dish_id: Annotated[
        str | None, Field(max_length=20, description="The user clicked this dish. It is chosen without using Gemini.")
    ] = None


@router.get("/chats")
async def list_chats(user: User, database: Db) -> list[dict[str, Any]]:
    return await history.list_chats(database, user["id"])


@router.get("/chats/{chat_id}")
async def read_chat(chat_id: str, user: User, database: Db) -> list[dict[str, Any]]:
    return history.for_website(await history.load_turns(database, user["id"], chat_id))


@router.get("/chats/{chat_id}/options")
async def read_options(chat_id: str, user: User, database: Db) -> SearchResult:
    """Dishes the user can choose instead of the one in the cart. They fit the profile and what was said in the chat."""
    return await dish_options(database, user, await history.load_turns(database, user["id"], chat_id))


@router.post("/chat")
async def chat(
    body: ChatMessage, request: Request, user: User, database: Db, credentials: Credentials
) -> StreamingResponse:
    """Send a message to Genie. The answer is a stream of server-sent events, one JSON object each."""
    if not body.dish_id and not settings.gemini_api_key:
        raise AppError("NO_GEMINI_KEY", "GEMINI_API_KEY is not set. See backend/.env.example.", 503)
    if user["id"] in _busy:
        raise AppError("BUSY", "Genie is still answering your last message.", 409)
    assert credentials
    events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    # The MCP server is part of this same app, so requests to /mcp are handed to the app directly. They pass the same
    # login check as requests from outside. The host in the address is not used.
    turn = run_turn(
        database, user, credentials.credentials, body.message, llm=None if body.dish_id else gemini(), mcp_url="http://twiggy/mcp",
        chat_id=body.chat_id, dish_id=body.dish_id, transport=httpx2.ASGITransport(app=request.app),
    )

    async def work() -> None:
        try:
            async for event in turn:
                events.put_nowait(event)
        finally:
            _busy.discard(user["id"])
            events.put_nowait(None)

    # A separate task, so a turn that is placing an order still finishes and is saved if the user closes the page.
    _busy.add(user["id"])
    task = asyncio.create_task(work())
    _running.add(task)
    task.add_done_callback(_running.discard)

    async def stream() -> AsyncIterator[str]:
        while (event := await events.get()) is not None:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
