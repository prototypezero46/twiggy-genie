"""Turns the Twiggy MCP tools into LangChain tools, with the checks that only the chat can make.

The MCP server enforces the saved diet and allergens. It cannot see whether the user really said yes, or that they
said "no peanuts" a minute ago, so those checks are here.
"""

from collections.abc import AsyncIterator
from typing import Any

import asyncpg
from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool, ToolException
from mcp import Client

from .history import Turn, tool_result
from .limits import ChatLimits, chat_conflict

Result = tuple[str, dict[str, Any]]


async def run_call(tools: dict[str, StructuredTool], call: Any, turn: Turn) -> AsyncIterator[dict[str, Any]]:
    """Run one tool call and add its result to the turn. Yields an event before and after."""
    yield {"type": "tool", "id": call["id"], "name": call["name"], "args": call["args"]}
    if call["name"] in tools:
        result = await tools[call["name"]].ainvoke(call)
    else:
        result = ToolMessage("There is no such tool.", tool_call_id=call["id"], status="error")
    turn.append(result)
    yield {"type": "tool_result", **tool_result(result)}


class GuardedTools:
    """The eight MCP tools for one chat turn."""

    def __init__(self, client: Client, db: asyncpg.Pool, user_id: str, limits: ChatLimits, approved_id: str | None):
        self.client = client
        self.db = db
        self.user_id = user_id
        self.limits = limits
        self.approved_id = approved_id
        self.needs_second_yes = False

    async def as_langchain(self) -> dict[str, StructuredTool]:
        """Ask the MCP server which tools it has, and wrap each one for LangChain."""
        listed = (await self.client.list_tools()).tools
        return {t.name: self._wrap(t.name, t.description or "", t.input_schema) for t in listed}

    def _wrap(self, name: str, description: str, schema: dict[str, Any]) -> StructuredTool:
        async def run(**args: Any) -> Result:
            check = getattr(self, f"_before_{name}", None)
            if check:
                args = await check(args)
            text, data = await self._call(name, args)
            if name == "place_order":
                self.needs_second_yes = not data["placed"]
            if name == "preview_order":
                await self._check_cart(data)
            return text, data

        return StructuredTool(
            name=name,
            description=description,
            args_schema=schema,
            coroutine=run,
            response_format="content_and_artifact",  # text for the model, data for our own code and the website
            handle_tool_error=True,  # a ToolException becomes a message the model can read
        )

    async def _call(self, name: str, args: dict[str, Any]) -> Result:
        result = await self.client.call_tool(name, args)
        text = "\n".join(part.text for part in result.content if part.type == "text")
        if result.is_error:
            raise ToolException(text)
        return text, result.structured_content or {}

    # --- checks before a tool runs. Each returns the arguments to use, or raises to refuse. ---

    async def _before_search_restaurants(self, args: dict[str, Any]) -> dict[str, Any]:
        avoid = {*(args.get("exclude_allergens") or []), *self.limits.allergens}
        veg_only = bool(args.get("veg_only")) or self.limits.diet in ("veg", "jain")
        return args | {"exclude_allergens": sorted(avoid), "veg_only": veg_only}

    async def _before_add_to_cart(self, args: dict[str, Any]) -> dict[str, Any]:
        if args.get("quantity") != 0:
            await self._check_dishes([args.get("dish_id")])
        if "mode" not in args and await self.db.fetchval(
            "SELECT 1 FROM cart_items WHERE user_id = $1 AND dish_id = $2", self.user_id, str(args.get("dish_id"))
        ):
            # Without this, "make it two" can turn one dish into three.
            raise ToolException(
                "MODE_NEEDED: This dish is already in the cart. Send mode 'set' to make the quantity exactly this "
                "('make it two'), or 'add' to add this many more ('two more')."
            )
        return args

    async def _before_preview_order(self, args: dict[str, Any]) -> dict[str, Any]:
        self._stop_for_second_yes()
        return args

    async def _before_place_order(self, args: dict[str, Any]) -> dict[str, Any]:
        self._stop_for_second_yes()
        if not self.approved_id or args.get("confirmation_id") != self.approved_id:
            raise ToolException(
                "NEEDS_YES: Nothing was ordered. The user has not said a plain yes to the latest preview. "
                "Call preview_order, show it, and wait for their next message."
            )
        self.approved_id = None  # one yes, one order
        return args

    def _stop_for_second_yes(self) -> None:
        """Above ₹2,000 the turn ends here. A new preview would cancel the second id and start the two yeses again."""
        if self.needs_second_yes:
            raise ToolException(
                "NEEDS_SECOND_YES: Nothing is ordered yet, and no more tools are needed. Tell the user the total is "
                "above ₹2,000 and ask them to say yes once more."
            )

    async def _check_cart(self, preview: dict[str, Any]) -> None:
        """Food may have been in the cart before the user mentioned the limit."""
        await self._check_dishes([item["dish_id"] for item in preview["cart"]["items"]])

    async def _check_dishes(self, dish_ids: list[Any]) -> None:
        rows = await self.db.fetch("SELECT * FROM dishes WHERE id = ANY($1::text[])", [str(i) for i in dish_ids])
        problems = [p for row in rows if (p := chat_conflict(row, self.limits))]
        if problems:
            raise ToolException(f"CHAT_LIMIT: {' '.join(problems)} The user said so in this chat. Leave it out.")
