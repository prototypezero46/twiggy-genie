"""Saves the chat in Postgres. One row is one turn: the user's message and everything Genie did to answer it."""

import json
from typing import Any

import asyncpg
from langchain_core.messages import (
    AIMessage, BaseMessage, HumanMessage, ToolMessage, messages_from_dict, messages_to_dict,
)

Turn = list[BaseMessage]

FIRST_CHAT = "first"
"""The chat that a message goes to when it does not name one. Older chats have this id too."""


async def list_chats(db: asyncpg.Pool, user_id: str) -> list[dict[str, Any]]:
    """The user's chats, the last used one first. The title is the first message the user sent."""
    rows = await db.fetch(
        """
        SELECT chat_id AS id, max(created_at) AS updated_at,
               (array_agg(messages -> 0 -> 'data' ->> 'content' ORDER BY id))[1] AS title
        FROM chat_turns WHERE user_id = $1 GROUP BY chat_id ORDER BY max(id) DESC
        """,
        user_id,
    )
    return [dict(row) for row in rows]


async def load_turns(db: asyncpg.Pool, user_id: str, chat_id: str) -> list[Turn]:
    rows = await db.fetch(
        "SELECT messages FROM chat_turns WHERE user_id = $1 AND chat_id = $2 ORDER BY id", user_id, chat_id
    )
    return [messages_from_dict(json.loads(row["messages"])) for row in rows]


async def save_turn(db: asyncpg.Pool, user_id: str, chat_id: str, turn: Turn) -> None:
    await db.execute(
        "INSERT INTO chat_turns (user_id, chat_id, messages) VALUES ($1, $2, $3::jsonb)",
        user_id, chat_id, json.dumps(messages_to_dict(turn)),
    )


def tool_result(message: ToolMessage) -> dict[str, Any]:
    ok = message.status != "error"
    return {"id": message.tool_call_id, "ok": ok, "data": message.artifact, "error": None if ok else message.text}


def for_website(turns: list[Turn]) -> list[dict[str, Any]]:
    """The chat as the website draws it: messages made of text parts and tool parts."""
    messages: list[dict[str, Any]] = []
    for turn in turns:
        parts: list[dict[str, Any]] = []
        results = {m.tool_call_id: tool_result(m) for m in turn if isinstance(m, ToolMessage)}
        for message in turn:
            if isinstance(message, HumanMessage):
                messages.append({"role": "user", "parts": [{"type": "text", "text": message.text}]})
            elif isinstance(message, AIMessage):
                if message.text:
                    parts.append({"type": "text", "text": message.text})
                for call in message.tool_calls:
                    parts.append({
                        "type": "tool", "id": call["id"], "name": call["name"], "args": call["args"],
                        "result": results.get(call["id"]),
                    })
        messages.append({"role": "assistant", "parts": parts})
    return messages
