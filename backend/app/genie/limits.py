"""Allergies and diets the user mentions in the chat. They are added to the saved profile's rules."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..guardrails import KNOWN_ALLERGENS, Diet, blocked_reason, normalize_allergens

ALLERGY = r"allergic to|allergy to|allergies to|intolerant to"
AVOID = r"no|without|avoid|exclude|free of|free from|can't eat|cannot eat|can't have|don't eat"
BEFORE = re.compile(rf"\b(?:(?P<allergy>{ALLERGY})|{AVOID})\s+")
AFTER = re.compile(r"\b((?:tree )?[a-z]+)[\s-]+(?:se |ki )?(?:free|allergy|allergies|intolerant)\b")
DIET = re.compile(
    r"\b(?:i am|i'm|im|we are|we're) (?:an? )?(?:strict |pure )?(vegetarian|vegan|veg|jain|eggetarian)\b"
)
JOINERS = {",", "and", "or", "any", "all", "&", "/"}
# "No paneer" is about one ingredient, not about all dairy. "Allergic to paneer" is about dairy.
INGREDIENTS = {"paneer", "cheese", "ghee"}


@dataclass
class ChatLimits:
    allergens: set[str] = field(default_factory=set)
    diet: Diet | None = None


def _known(words: str) -> list[str]:
    """The allergens a word stands for, or an empty list when it is not an allergen."""
    found = normalize_allergens([words])
    return found if set(found) <= set(KNOWN_ALLERGENS) else []


def _read_list(text: str, *, allergy: bool) -> set[str]:
    """Read "peanuts, soy and eggs ..." up to the first word that is not an allergen."""
    words = re.findall(r"[a-z]+|\S", text)
    found: set[str] = set()
    i = 0
    while i < len(words):
        pair = _known(" ".join(words[i:i + 2])) if i + 1 < len(words) else []
        if pair:
            found.update(pair)
            i += 2
            continue
        single = _known(words[i])
        if single and (allergy or words[i] not in INGREDIENTS):
            found.update(single)
        elif words[i] not in JOINERS:
            break
        i += 1
    return found


def limits_from(user_texts: Iterable[str]) -> ChatLimits:
    limits = ChatLimits()
    for raw in user_texts:
        text = raw.lower().replace("’", "'")
        for match in BEFORE.finditer(text):
            allergy = match["allergy"] is not None
            if allergy and re.search(r"(\bnot|n't|\bno longer)\s*$", text[:match.start()]):
                continue
            limits.allergens |= _read_list(text[match.end():], allergy=allergy)
        for match in AFTER.finditer(text):  # "peanut allergy", "gluten-free", "peanut se allergy hai"
            limits.allergens.update(_known(match[1]) or _known(match[1].split()[-1]))
        if said := DIET.search(text):
            limits.diet = {"jain": "jain", "eggetarian": "eggetarian"}.get(said[1], "veg")
            if said[1] == "vegan":
                limits.allergens |= {"dairy", "egg"}
    return limits


def chat_conflict(dish: Mapping[str, Any], limits: ChatLimits) -> str | None:
    """Why a dish breaks what the user said in this chat, or None when it is fine."""
    reason = blocked_reason(dish, limits.diet or "nonveg", sorted(limits.allergens))
    return reason[1] if reason else None
