"""The safety rules. Every path that can put food in a cart or an order goes through check_dish."""

import re
from collections.abc import Iterable, Mapping
from typing import Any, Literal

from .errors import AppError

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]

KNOWN_ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")

_ALIASES: dict[str, tuple[str, ...]] = {
    "milk": ("dairy",), "lactose": ("dairy",), "cheese": ("dairy",), "paneer": ("dairy",), "ghee": ("dairy",),
    "wheat": ("gluten",), "maida": ("gluten",),
    "groundnut": ("peanut",), "moongphali": ("peanut",),
    "nut": ("peanut", "tree_nut"),
    "treenut": ("tree_nut",), "cashew": ("tree_nut",), "almond": ("tree_nut",), "walnut": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "soya": ("soy",), "soybean": ("soy",),
    "prawn": ("shellfish",), "shrimp": ("shellfish",), "crab": ("shellfish",), "lobster": ("shellfish",),
    "crustacean": ("shellfish",),
}

_DIET_ALIASES = {
    "vegetarian": "veg", "non-veg": "nonveg", "non_veg": "nonveg", "non veg": "nonveg",
    "non-vegetarian": "nonveg", "egg": "eggetarian",
}


def normalize_diet(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip().lower()
        return _DIET_ALIASES.get(value, value)
    return value


def normalize_allergens(values: Iterable[str]) -> list[str]:
    """Map what people type ("Peanuts", "tree nuts", "milk") to the dataset's allergen names.

    A name the dataset does not know is kept, and is matched against dish names instead.
    """
    found: set[str] = set()
    for value in values:
        key = re.sub(r"[\s\-]+", "_", value.strip().lower())
        if not key:
            continue
        singular = key[:-1] if key.endswith("s") and not key.endswith("ss") else key
        if key in KNOWN_ALLERGENS:
            found.add(key)
        elif singular in KNOWN_ALLERGENS:
            found.add(singular)
        else:
            found.update(_ALIASES.get(key) or _ALIASES.get(singular) or (singular,))
    return sorted(found)


def unverifiable_allergens(allergens: Iterable[str]) -> list[str]:
    return [a for a in allergens if a not in KNOWN_ALLERGENS]


def allergen_conflicts(dish: Mapping[str, Any], allergens: Iterable[str]) -> list[str]:
    name = dish["name"].lower()
    return [
        a for a in allergens
        if a in dish["allergens"] or (a not in KNOWN_ALLERGENS and a.replace("_", " ") in name)
    ]


def diet_allows(dish: Mapping[str, Any], diet: str) -> bool:
    match diet:
        case "nonveg":
            return True
        case "eggetarian":
            return dish["veg_type"] in ("veg", "egg")
        case "veg":
            return dish["veg_type"] == "veg"
        case "jain":
            return dish["veg_type"] == "veg" and dish["jain_friendly"]
    return False


def blocked_reason(dish: Mapping[str, Any], diet: str, allergens: Iterable[str]) -> tuple[str, str] | None:
    """Why this user must not get this dish, as (code, message), or None when it is safe."""
    if conflicts := allergen_conflicts(dish, allergens):
        return "ALLERGEN_BLOCKED", f"{dish['name']} contains {', '.join(conflicts)}, which the user is allergic to."
    if not diet_allows(dish, diet):
        kind = {"egg": "contains egg", "nonveg": "is non-vegetarian"}.get(dish["veg_type"], "is not Jain-friendly")
        return "DIET_BLOCKED", f"{dish['name']} {kind}, which does not fit the user's {diet} diet."
    return None


def check_dish(dish: Mapping[str, Any], user: Mapping[str, Any]) -> None:
    if reason := blocked_reason(dish, user["diet"], user["allergens"]):
        raise AppError(reason[0], f"{reason[1]} This cannot be overridden.", 422)
