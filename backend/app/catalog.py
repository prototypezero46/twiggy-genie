import re
from typing import Any, Literal

import asyncpg

from .errors import AppError
from .geo import travel_minutes
from .guardrails import allergen_conflicts, blocked_reason, diet_allows, normalize_allergens
from .models import Dish, Menu, MenuDish, Profile, Restaurant, RestaurantMatch, SearchResult

SortBy = Literal["rating", "price", "eta"]
DISHES_PER_RESTAURANT = 5

RESTAURANT_COLUMNS = "id, name, city, cuisine, lat, lng, rating, price_band, open_hours, is_open"
_FILLER = {"a", "an", "the", "and", "or", "with", "for", "from", "some", "food", "dish", "order", "please"}


def _words(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words]


def _restaurant(row: Any, user: dict[str, Any]) -> dict[str, Any]:
    fields = {k: row[k] for k in ("id", "name", "city", "cuisine", "rating", "price_band", "open_hours", "is_open")}
    return fields | {"travel_minutes": travel_minutes(row["lat"], row["lng"], user["lat"], user["lng"])}


def _dish(row: Any, travel: int) -> dict[str, Any]:
    fields = {k: row[k] for k in ("id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "rating")}
    return fields | {"eta_minutes": row["prep_minutes"] + travel}


async def search(
    db: asyncpg.Pool,
    user: dict[str, Any],
    *,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    include_closed: bool = False,
    sort_by: SortBy = "rating",
    limit: int = 5,
) -> SearchResult:
    """Find dishes in the user's city that match, drop the unsafe ones, and group them by restaurant."""
    restaurants = await db.fetch(f"SELECT {RESTAURANT_COLUMNS} FROM restaurants WHERE city = $1", user["city"])
    if cuisine:
        known = {r["cuisine"].lower() for r in await db.fetch("SELECT DISTINCT cuisine FROM restaurants")}
        if cuisine.strip().lower() not in known:
            raise AppError("UNKNOWN_CUISINE", f"Cuisines are: {', '.join(sorted(c.title() for c in known))}.", 422)
        restaurants = [r for r in restaurants if r["cuisine"].lower() == cuisine.strip().lower()]
    by_id = {
        r["id"]: _restaurant(r, user) for r in restaurants
        if (include_closed or r["is_open"]) and (min_rating is None or r["rating"] >= min_rating)
    }
    rows = await db.fetch("SELECT * FROM dishes WHERE restaurant_id = ANY($1::text[])", list(by_id))

    wanted = [w for w in _words(query or "") if w not in _FILLER]
    allergens = sorted({*user["allergens"], *normalize_allergens(exclude_allergens or [])})
    hidden_allergens = hidden_diet = 0
    matches: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        place = by_id[row["restaurant_id"]]
        dish = _dish(row, place["travel_minutes"])
        haystack = set(_words(f"{row['name']} {place['name']} {place['cuisine']}"))
        if (
            not all(w in haystack for w in wanted)
            or (max_price is not None and row["price"] > max_price)
            or (max_eta_minutes is not None and dish["eta_minutes"] > max_eta_minutes)
            or (min_spice is not None and row["spice_level"] < min_spice)
            or (max_spice is not None and row["spice_level"] > max_spice)
        ):
            continue
        if allergen_conflicts(row, allergens):
            hidden_allergens += 1
        elif not diet_allows(row, user["diet"]) or (veg_only and row["veg_type"] != "veg"):
            hidden_diet += 1
        else:
            matches.setdefault(place["id"], []).append(dish)

    def dish_key(d: dict[str, Any]) -> tuple[Any, ...]:
        primary = {"rating": -d["rating"], "price": d["price"], "eta": d["eta_minutes"]}[sort_by]
        return primary, -d["rating"], d["price"], d["id"]

    results = []
    for restaurant_id, dishes in matches.items():
        dishes.sort(key=dish_key)
        results.append((dish_key(dishes[0]), restaurant_id, dishes))
    results.sort(key=lambda r: ((-by_id[r[1]]["rating"],) if sort_by == "rating" else ()) + r[0])
    return SearchResult(
        profile=Profile(**{k: user[k] for k in Profile.model_fields}),
        total_restaurants=len(results),
        restaurants=[
            RestaurantMatch(
                **by_id[rid], matching_dish_count=len(dishes),
                dishes=[Dish(**d) for d in dishes[:DISHES_PER_RESTAURANT]],
            )
            for _, rid, dishes in results[:limit]
        ],
        hidden_for_allergens=hidden_allergens,
        hidden_for_diet=hidden_diet,
    )


async def menu(db: asyncpg.Pool, user: dict[str, Any], restaurant_id: str) -> Menu:
    row = await db.fetchrow(f"SELECT {RESTAURANT_COLUMNS} FROM restaurants WHERE id = $1", restaurant_id)
    if not row:
        raise AppError("RESTAURANT_NOT_FOUND", "There is no restaurant with this id.", 404)
    place = _restaurant(row, user)
    dishes = []
    for d in await db.fetch("SELECT * FROM dishes WHERE restaurant_id = $1 ORDER BY id", restaurant_id):
        reason = blocked_reason(d, user["diet"], user["allergens"])
        dishes.append(MenuDish(
            **_dish(d, place["travel_minutes"]), allowed=reason is None, blocked_reason=reason[1] if reason else None,
        ))
    return Menu(restaurant=Restaurant(**place), deliverable=row["city"] == user["city"], dishes=dishes)
