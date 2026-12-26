from typing import Any, Literal

import asyncpg

from .errors import AppError
from .geo import travel_minutes
from .guardrails import check_dish
from .models import Cart, CartLine

MAX_QUANTITY = 50


async def lock_cart(conn: asyncpg.Connection, user_id: str) -> None:
    """Serialise everything that reads or changes one user's cart inside a transaction."""
    await conn.execute("INSERT INTO carts (user_id) VALUES ($1) ON CONFLICT DO NOTHING", user_id)
    await conn.execute("SELECT 1 FROM carts WHERE user_id = $1 FOR UPDATE", user_id)


async def load_lines(conn: asyncpg.Connection | asyncpg.Pool, user_id: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        """SELECT d.*, c.quantity, r.name AS restaurant_name, r.rating AS restaurant_rating, r.city, r.is_open, r.lat, r.lng
           FROM cart_items c JOIN dishes d ON d.id = c.dish_id JOIN restaurants r ON r.id = d.restaurant_id
           WHERE c.user_id = $1 ORDER BY d.id""",
        user_id,
    )


def check_restaurant(row: Any, user: dict[str, Any], name: str) -> None:
    if not row["is_open"]:
        raise AppError("RESTAURANT_CLOSED", f"{name} is closed and cannot take orders.", 409)
    if row["city"] != user["city"]:
        raise AppError("NOT_DELIVERABLE", f"{name} is in {row['city']}, but the user is in {user['city']}.", 409)


def build_cart(lines: list[asyncpg.Record], user: dict[str, Any]) -> Cart:
    if not lines:
        return Cart(budget=user["budget"])
    first = lines[0]
    total = sum(r["price"] * r["quantity"] for r in lines)
    return Cart(
        restaurant_id=first["restaurant_id"],
        restaurant_name=first["restaurant_name"],
        restaurant_rating=first["restaurant_rating"],
        items=[
            CartLine(dish_id=r["id"], name=r["name"], quantity=r["quantity"], price=r["price"],
                     line_total=r["price"] * r["quantity"])
            for r in lines
        ],
        total=total,
        eta_minutes=max(r["prep_minutes"] for r in lines)
        + travel_minutes(first["lat"], first["lng"], user["lat"], user["lng"]),
        budget=user["budget"],
        over_budget=user["budget"] is not None and total > user["budget"],
    )


async def view(db: asyncpg.Pool, user: dict[str, Any]) -> Cart:
    return build_cart(await load_lines(db, user["id"]), user)


async def add(
    db: asyncpg.Pool,
    user: dict[str, Any],
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set"] = "add",
    replace_cart: bool = False,
) -> Cart:
    async with db.acquire() as conn, conn.transaction():
        await lock_cart(conn, user["id"])
        if mode == "set" and quantity == 0:
            await conn.execute("DELETE FROM cart_items WHERE user_id = $1 AND dish_id = $2", user["id"], dish_id)
            return build_cart(await load_lines(conn, user["id"]), user)
        if quantity < 1:
            raise AppError("BAD_QUANTITY", "Quantity must be at least 1. To remove a dish, use mode 'set' with 0.", 422)

        dish = await conn.fetchrow("SELECT * FROM dishes WHERE id = $1", dish_id)
        if not dish:
            raise AppError("DISH_NOT_FOUND", "There is no dish with this id.", 404)
        check_dish(dish, user)
        place = await conn.fetchrow("SELECT name, city, is_open FROM restaurants WHERE id = $1", dish["restaurant_id"])
        check_restaurant(place, user, place["name"])

        lines = await load_lines(conn, user["id"])
        if lines and lines[0]["restaurant_id"] != dish["restaurant_id"]:
            if not replace_cart:
                raise AppError(
                    "DIFFERENT_RESTAURANT",
                    f"The cart has food from {lines[0]['restaurant_name']}, and an order can only come from one "
                    f"restaurant. If the user wants to start over with {place['name']}, send replace_cart=true.",
                    409,
                )
            await conn.execute("DELETE FROM cart_items WHERE user_id = $1", user["id"])
            lines = []
        current = next((r["quantity"] for r in lines if r["id"] == dish_id), 0)
        new = quantity if mode == "set" else current + quantity
        if new > MAX_QUANTITY:
            raise AppError("BAD_QUANTITY", f"At most {MAX_QUANTITY} of one dish per order.", 422)
        await conn.execute(
            """INSERT INTO cart_items (user_id, dish_id, quantity) VALUES ($1, $2, $3)
               ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
            user["id"], dish_id, new,
        )
        return build_cart(await load_lines(conn, user["id"]), user)


async def clear(db: asyncpg.Pool, user: dict[str, Any]) -> Cart:
    await db.execute("DELETE FROM cart_items WHERE user_id = $1", user["id"])
    return Cart(budget=user["budget"])
