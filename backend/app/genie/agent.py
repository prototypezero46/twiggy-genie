"""The agent loop, written with LangChain.

    1. Send the chat to Gemini together with the list of tools.
    2. If Gemini asks for tools, run them, add the results to the chat, and go back to 1.
    3. If it answers with text only, the turn is over.

When the user clicks a dish instead of typing, choice.py takes the place of these steps.
"""

import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx2
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage, BaseMessage, BaseMessageChunk, HumanMessage, SystemMessage, ToolMessage, message_chunk_to_message,
)
from langchain_core.tools import StructuredTool
from langchain_google_genai import ChatGoogleGenerativeAI
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from .. import cart as carts
from ..config import settings
from . import history
from .choice import choose_dish
from .consent import confirmed_id
from .limits import limits_from
from .prompt import system_prompt
from .tools import GuardedTools, run_call

log = logging.getLogger(__name__)

MAX_STEPS = 12
TURNS_SENT = 15
"""How many past turns Gemini sees. The allergy rules read the whole chat."""

Event = dict[str, Any]


class TooManySteps(Exception):
    """The model kept calling tools without giving an answer."""


def gemini() -> BaseChatModel:
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model, google_api_key=settings.gemini_api_key, thinking_config={"thinking_level": "low"},
        max_retries=2, timeout=45,
    )


async def run_turn(
    db: asyncpg.Pool, user: dict[str, Any], token: str, text: str, *, llm: BaseChatModel | None, mcp_url: str,
    chat_id: str = history.FIRST_CHAT, dish_id: str | None = None, transport: httpx2.AsyncBaseTransport | None = None,
) -> AsyncIterator[Event]:
    """Answer one message. Yields an event for each piece of text and each tool call, then saves the turn.

    With a `dish_id`, the user clicked that dish, and Gemini is not used. With a `transport`, MCP requests
    go through it instead of the network.
    """
    started = time.monotonic()
    past = await history.load_turns(db, user["id"], chat_id)
    turn: history.Turn = [HumanMessage(text)]
    said = [m.text for t in [*past, turn] for m in t if isinstance(m, HumanMessage)]
    cart = await carts.view(db, user)
    system = SystemMessage(system_prompt(user, cart))
    recent = [m for t in past[-TURNS_SENT:] for m in t]
    error = None

    try:
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, transport=transport, timeout=30) as http,
            Client(streamable_http_client(mcp_url, http_client=http)) as client,
        ):
            approved = confirmed_id(past[-1] if past else [], text)
            tools = await GuardedTools(client, db, user["id"], limits_from(said), approved).as_langchain()
            if dish_id:
                steps = choose_dish(tools, cart, dish_id, turn)
            else:
                assert llm
                steps = _ask_model(llm.bind_tools(list(tools.values())), tools, [system, *recent], turn)
            async for event in steps:
                yield event
    except Exception as cause:
        log.exception("Genie could not finish a reply")
        error = explain(cause)

    if error:
        yield {"type": "error", "message": error}
        # Keep what was already done, for example a changed cart, so the next turn knows about it.
        turn = _finished_part(turn)
        turn.append(AIMessage(error))
    await history.save_turn(db, user["id"], chat_id, turn)

    usage = [m.usage_metadata for m in turn if isinstance(m, AIMessage) and m.usage_metadata]
    yield {
        "type": "done", "model": settings.gemini_model, "ms": round((time.monotonic() - started) * 1000),
        "tool_calls": sum(isinstance(m, ToolMessage) for m in turn),
        "input_tokens": sum(u["input_tokens"] for u in usage), "output_tokens": sum(u["output_tokens"] for u in usage),
    }


async def _ask_model(
    model: Any, tools: dict[str, StructuredTool], before: list[BaseMessage], turn: history.Turn
) -> AsyncIterator[Event]:
    """The loop described at the top of this file. Adds every message to the turn."""
    for _ in range(MAX_STEPS):
        reply: BaseMessageChunk | None = None
        async for chunk in model.astream([*before, *turn]):
            if chunk.text:
                yield {"type": "text", "text": chunk.text}
            reply = chunk if reply is None else reply + chunk
        if reply is None:
            raise RuntimeError("The model sent an empty reply.")
        message = message_chunk_to_message(reply)
        turn.append(message)
        if not message.tool_calls:
            return
        for call in message.tool_calls:
            async for event in run_call(tools, call, turn):
                yield event
    raise TooManySteps


def _finished_part(turn: history.Turn) -> history.Turn:
    """Drop a trailing request for tools that did not all run, because Gemini rejects a call without a result."""
    answered = {m.tool_call_id for m in turn if isinstance(m, ToolMessage)}
    for i, message in enumerate(turn):
        if isinstance(message, AIMessage) and any(c["id"] not in answered for c in message.tool_calls):
            done = [c for c in message.tool_calls if c["id"] in answered]
            if not done:
                return turn[:i]
            return [*turn[:i], message.model_copy(update={"tool_calls": done}), *turn[i + 1:]]
    return turn


def explain(cause: BaseException) -> str:
    # The MCP client's task groups wrap whatever went wrong in an ExceptionGroup, which hides the real message.
    while isinstance(cause, BaseExceptionGroup):
        cause = cause.exceptions[0]
    if isinstance(cause, TooManySteps):
        return "That took too many steps. Try asking for one thing at a time."
    text = str(cause)
    if "RESOURCE_EXHAUSTED" in text or "429" in text:
        return "Genie has hit its Gemini usage limit. Wait a minute and try again."
    if "UNAVAILABLE" in text or "503" in text:
        return "Gemini is busy right now. Try again in a moment."
    return "Something went wrong on our side. Try again."
