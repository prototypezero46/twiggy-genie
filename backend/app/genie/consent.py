"""Decides whether the user really said yes to the order they were shown."""

import re
from collections.abc import Sequence

from langchain_core.messages import BaseMessage, ToolMessage

YES = set(
    "yes yeah yep yup yess ya sure ok okay confirm confirmed proceed haan han haa ha ji हाँ हां जी".split()
)
YES_PHRASES = re.compile(
    r"\b(go ahead|do it|order it|place it|place (the|my|this) order|kar do|theek hai|thik hai)\b"
)
FILLER = set(
    "please pls the my this that it order place now go ahead do for me genie thanks thank you all looks sounds good "
    "great perfect fine and i again so just kar do karo theek thik hai de dena bhai".split()
)


def is_plain_yes(text: str) -> bool:
    """Every word must be on the lists above, so "yes, but make it two" is not a yes.

    When unsure this returns False, and Genie asks again.
    """
    if "?" in text:
        return False
    words = re.sub(r"[^\w\s'\u0900-\u097F]", " ", text.lower()).split()
    if not words or any(w not in YES and w not in FILLER for w in words):
        return False
    return any(w in YES for w in words) or bool(YES_PHRASES.search(" ".join(words)))


def confirmed_id(last_turn: Sequence[BaseMessage], text: str) -> str | None:
    """The confirmation id the user has just said yes to, if any.

    It must come from the reply directly before the yes. So a yes to some other question cannot place an order, and
    neither can a preview made in the same turn. The second id for orders above ₹2,000 follows the same rule, which
    is what makes the user say yes twice.
    """
    if not is_plain_yes(text):
        return None
    found = None
    for message in last_turn:
        if not isinstance(message, ToolMessage) or message.status == "error":
            continue
        data = message.artifact or {}
        if message.name == "preview_order":
            found = data["confirmation_id"]
        elif message.name == "place_order":
            found = data.get("second_confirmation_id")
        elif message.name == "add_to_cart":
            found = None  # the cart is no longer what the user saw
    return found
