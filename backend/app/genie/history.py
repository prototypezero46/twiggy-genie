"""Saves the chat in Postgres. One row is one turn: the user's message and everything Genie did to answer it."""

import json
from typing import Any

import asyncpg
from langchain_core.messages import (
    AIMessage, BaseMessage, HumanMessage, ToolMessage, messages_from_dict, messages_to_dict,
)

Turn = list[BaseMessage]


async def load_turns(db: asyncpg.Pool, user_id: str) -> list[Turn]:
    rows = await db.fetch("SELECT messages FROM chat_turns WHERE user_id = $1 ORDER BY id", user_id)
    return [messages_from_dict(json.loads(row["messages"])) for row in rows]


async def save_turn(db: asyncpg.Pool, user_id: str, turn: Turn) -> None:
    await db.execute(
        "INSERT INTO chat_turns (user_id, messages) VALUES ($1, $2::jsonb)", user_id, json.dumps(messages_to_dict(turn))
    )


async def clear(db: asyncpg.Pool, user_id: str) -> None:
    await db.execute("DELETE FROM chat_turns WHERE user_id = $1", user_id)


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
