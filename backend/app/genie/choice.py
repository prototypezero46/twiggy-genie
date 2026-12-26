"""What happens when the user clicks Choose on a dish in a list of search results.

The click says exactly which dish is wanted, so Gemini isn't needed. The same guarded tools run in the same order, so the
allergy and diet checks apply, and the order still needs a yes to the preview.
"""

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool

from ..models import Cart
from .history import Turn
from .tools import run_call

REASONS = {
    "ALLERGEN_BLOCKED": "it contains something you are allergic to",
    "DIET_BLOCKED": "it doesn't fit your diet",
    "CHAT_LIMIT": "it doesn't fit what you said you can eat in this chat",
    "RESTAURANT_CLOSED": "the restaurant is closed right now",
    "NOT_DELIVERABLE": "the restaurant doesn't deliver to your city",
}


async def choose_dish(
    tools: dict[str, StructuredTool], cart: Cart, dish_id: str, turn: Turn
) -> AsyncIterator[dict[str, Any]]:
    """Make this dish the only one in the cart and preview the order. Adds to the turn and yields events, as Gemini's
    loop in agent.py does."""

    async def use(name: str, **args: Any) -> AsyncIterator[dict[str, Any]]:
        call = {"name": name, "args": args, "id": f"choice_{uuid4().hex}", "type": "tool_call"}
        turn.append(AIMessage("", tool_calls=[call]))
        async for event in run_call(tools, call, turn):
            yield event

    def failed() -> bool:
        return isinstance(turn[-1], ToolMessage) and turn[-1].status == "error"

    # "Biryani for two" and then another dish still means two portions.
    quantity = cart.items[0].quantity if len(cart.items) == 1 else 1
    # Add first and remove the rest after, so the cart stays as it was when the dish is refused.
    async for event in use("add_to_cart", dish_id=dish_id, quantity=quantity, mode="set", replace_cart=True):
        yield event
    if failed():
        reason = next((why for code, why in REASONS.items() if code in turn[-1].text), "something went wrong")
        text = f"I can't choose that dish, because {reason}. Your cart hasn't changed."
    else:
        kept = {item["dish_id"] for item in turn[-1].artifact["items"]}
        for item in cart.items:
            if item.dish_id != dish_id and item.dish_id in kept:
                async for event in use("add_to_cart", dish_id=item.dish_id, quantity=0, mode="set"):
                    yield event
        async for event in use("preview_order"):
            yield event
        if failed():
            text = "The dish is in your cart, but I couldn't check the order. Ask me to try again."
        else:
            order = turn[-1].artifact
            [item] = order["cart"]["items"]
            text = (
                f"Your cart now has {item['quantity']} × {item['name']} from {order['cart']['restaurant_name']} for "
                f"₹{order['total']}, arriving in about {order['eta_minutes']} minutes. Shall I place it?"
            )
    turn.append(AIMessage(text))
    yield {"type": "text", "text": text}
