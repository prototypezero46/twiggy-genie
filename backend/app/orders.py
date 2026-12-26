import asyncio
import hashlib
import json
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg

from . import cart as carts
from .config import HIGH_VALUE_THRESHOLD, settings
from .errors import AppError
from .geo import travel_minutes
from .guardrails import check_dish, unverifiable_allergens
from .models import CartLine, Order, OrderEvent, OrderPreview, PlaceOrderResult
from .users import get_user

log = logging.getLogger(__name__)

FLOW = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
FINISHED = ("DELIVERED", "CANCELLED")
CANCELLABLE = ("PLACED", "ACCEPTED")
ACCEPT_AFTER = 1
COOK_AFTER = 5

_new_order = asyncio.Event()
"""Wakes the simulator, which sleeps while no order is on its way."""


# --- preview and place -------------------------------------------------------------------------


async def _checked_cart(conn: asyncpg.Connection, user: dict[str, Any]) -> list[asyncpg.Record]:
    """Load the cart and re-run every rule, since the profile or restaurant may have changed since adding."""
    lines = await carts.load_lines(conn, user["id"])
    if not lines:
        raise AppError("CART_EMPTY", "The cart is empty.", 409)
    carts.check_restaurant(lines[0], user, lines[0]["restaurant_name"])
    for line in lines:
        check_dish(line, user)
    return lines


def _fingerprint(lines: list[asyncpg.Record], user: dict[str, Any]) -> str:
    """Identifies exactly what the user saw: dishes, quantities, prices and the address."""
    seen = [[r["id"], r["quantity"], r["price"]] for r in lines] + [user["address"], user["lat"], user["lng"]]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()


async def _new_confirmation(conn: asyncpg.Connection, user_id: str, fingerprint: str, stage: int) -> tuple[str, datetime]:
    """Issue a confirmation id and cancel the user's earlier ones."""
    await conn.execute("UPDATE confirmations SET used_at = now() WHERE user_id = $1 AND used_at IS NULL", user_id)
    confirmation_id = f"cnf_{secrets.token_urlsafe(18)}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.confirmation_ttl_seconds)
    await conn.execute(
        "INSERT INTO confirmations (id, user_id, fingerprint, stage, expires_at) VALUES ($1, $2, $3, $4, $5)",
        confirmation_id, user_id, fingerprint, stage, expires_at,
    )
    return confirmation_id, expires_at


async def preview(db: asyncpg.Pool, user: dict[str, Any]) -> OrderPreview:
    async with db.acquire() as conn, conn.transaction():
        await carts.lock_cart(conn, user["id"])
        user = await get_user(conn, user["id"])
        lines = await _checked_cart(conn, user)
        cart = carts.build_cart(lines, user)
        confirmation_id, expires_at = await _new_confirmation(conn, user["id"], _fingerprint(lines, user), stage=1)
    warnings = []
    if cart.over_budget:
        warnings.append(f"The total of ₹{cart.total} is above the usual budget of ₹{cart.budget}.")
    if unknown := unverifiable_allergens(user["allergens"]):
        warnings.append(
            f"Restaurants do not report {', '.join(unknown)}. Only dish names were checked, so ask the "
            "restaurant before ordering."
        )
    high_value = cart.total > HIGH_VALUE_THRESHOLD
    if high_value:
        warnings.append(f"The total is above ₹{HIGH_VALUE_THRESHOLD}, so it needs a second yes.")
    return OrderPreview(
        confirmation_id=confirmation_id, expires_at=expires_at, cart=cart, total=cart.total,
        eta_minutes=cart.eta_minutes or 0, delivery_address=user["address"],
        needs_second_confirmation=high_value, warnings=warnings,
    )


async def place(db: asyncpg.Pool, user: dict[str, Any], confirmation_id: str) -> PlaceOrderResult:
    async with db.acquire() as conn, conn.transaction():
        await carts.lock_cart(conn, user["id"])
        user = await get_user(conn, user["id"])
        row = await conn.fetchrow(
            "SELECT *, expires_at <= now() AS expired FROM confirmations WHERE id = $1 AND user_id = $2 FOR UPDATE",
            confirmation_id, user["id"],
        )
        if not row:
            raise AppError("CONFIRMATION_INVALID", "Unknown confirmation id. Call preview_order first.", 409)
        if row["used_at"]:
            raise AppError("CONFIRMATION_USED", "This confirmation id was already used or replaced. Preview again.", 409)
        if row["expired"]:
            raise AppError("CONFIRMATION_EXPIRED", "This confirmation id has expired. Preview again.", 409)
        lines = await _checked_cart(conn, user)
        fingerprint = _fingerprint(lines, user)
        if fingerprint != row["fingerprint"]:
            raise AppError("CART_CHANGED", "The cart or address changed after the preview. Preview again.", 409)

        cart = carts.build_cart(lines, user)
        if cart.total > HIGH_VALUE_THRESHOLD and row["stage"] == 1:
            second_id, _ = await _new_confirmation(conn, user["id"], fingerprint, stage=2)
            return PlaceOrderResult(
                placed=False, second_confirmation_id=second_id,
                message=f"NOT placed yet. ₹{cart.total} is above ₹{HIGH_VALUE_THRESHOLD}. Ask the user to confirm "
                "the total once more, and only after a new yes call place_order with second_confirmation_id.",
            )

        await conn.execute("UPDATE confirmations SET used_at = now() WHERE id = $1", confirmation_id)
        first = lines[0]
        order_id = f"ord_{secrets.token_hex(8)}"
        placed_at = await conn.fetchval(
            """INSERT INTO orders (id, user_id, restaurant_id, confirmation_id, status, total, address,
                                   prep_minutes, travel_minutes)
               VALUES ($1, $2, $3, $4, 'PLACED', $5, $6, $7, $8) RETURNING placed_at""",
            order_id, user["id"], first["restaurant_id"], confirmation_id, cart.total, user["address"],
            max(r["prep_minutes"] for r in lines),
            travel_minutes(first["lat"], first["lng"], user["lat"], user["lng"]),
        )
        await conn.executemany(
            "INSERT INTO order_items (order_id, dish_id, name, price, quantity) VALUES ($1, $2, $3, $4, $5)",
            [(order_id, r["id"], r["name"], r["price"], r["quantity"]) for r in lines],
        )
        await conn.execute(
            "INSERT INTO order_events (order_id, status, at) VALUES ($1, 'PLACED', $2)", order_id, placed_at
        )
        await conn.execute("DELETE FROM cart_items WHERE user_id = $1", user["id"])
    _new_order.set()
    return PlaceOrderResult(
        placed=True, order_id=order_id, order=await track(db, user, order_id), message="Order placed."
    )


# --- simulator ---------------------------------------------------------------------------------


def timeline(prep_minutes: int, travel: int) -> dict[str, int]:
    """Simulated minutes after placing at which each status starts."""
    leaves = max(prep_minutes, COOK_AFTER + 1)
    return dict(zip(FLOW, (0, ACCEPT_AFTER, COOK_AFTER, leaves, leaves + travel), strict=True))


def _elapsed_minutes(order: Any) -> float:
    return (datetime.now(UTC) - order["placed_at"]).total_seconds() / 60 * settings.sim_speed


async def _advance(conn: asyncpg.Connection, order_id: str) -> asyncpg.Record:
    """Move one order to the status it should have by now, recording every step it passed through."""
    order = await conn.fetchrow("SELECT * FROM orders WHERE id = $1 FOR UPDATE", order_id)
    if order["status"] in FINISHED:
        return order
    starts = timeline(order["prep_minutes"], order["travel_minutes"])
    elapsed = _elapsed_minutes(order)
    due = [s for s in FLOW[FLOW.index(order["status"]) + 1:] if starts[s] <= elapsed]
    if not due:
        return order
    await conn.executemany(
        "INSERT INTO order_events (order_id, status, at) VALUES ($1, $2, $3)",
        [(order_id, s, order["placed_at"] + timedelta(minutes=starts[s] / settings.sim_speed)) for s in due],
    )
    return await conn.fetchrow("UPDATE orders SET status = $2 WHERE id = $1 RETURNING *", order_id, due[-1])


async def simulate_once(db: asyncpg.Pool) -> bool:
    """Move every active order forward. Returns whether there were any."""
    active = await db.fetch("SELECT id FROM orders WHERE status NOT IN ('DELIVERED', 'CANCELLED')")
    for row in active:
        async with db.acquire() as conn, conn.transaction():
            await _advance(conn, row["id"])
    return bool(active)


async def run_simulator(db: asyncpg.Pool, interval: float = 2.0) -> None:
    """Runs for as long as the server does. With no active orders it leaves the database alone, so Neon can sleep.

    Neon's free plan allows about 400 hours awake a month, and a query every two seconds would keep it awake.
    """
    while True:
        try:
            _new_order.clear()
            if not await simulate_once(db):
                await _new_order.wait()
        except Exception:
            log.exception("order simulator step failed")
        await asyncio.sleep(interval)


# --- track and cancel --------------------------------------------------------------------------


async def _owned(conn: asyncpg.Connection | asyncpg.Pool, user: dict[str, Any], order_id: str | None) -> str:
    found = await conn.fetchval(
        """SELECT id FROM orders WHERE user_id = $1 AND ($2::text IS NULL OR id = $2)
           ORDER BY placed_at DESC LIMIT 1""",
        user["id"], order_id,
    )
    if not found:
        raise AppError("ORDER_NOT_FOUND", "This user has no such order.", 404)
    return found


async def _describe(conn: asyncpg.Connection, order: asyncpg.Record) -> Order:
    items = await conn.fetch("SELECT * FROM order_items WHERE order_id = $1 ORDER BY dish_id", order["id"])
    events = await conn.fetch("SELECT status, at FROM order_events WHERE order_id = $1 ORDER BY at", order["id"])
    remaining = timeline(order["prep_minutes"], order["travel_minutes"])["DELIVERED"] - _elapsed_minutes(order)
    return Order(
        order_id=order["id"], status=order["status"], restaurant_id=order["restaurant_id"],
        restaurant_name=await conn.fetchval("SELECT name FROM restaurants WHERE id = $1", order["restaurant_id"]),
        items=[
            CartLine(dish_id=i["dish_id"], name=i["name"], quantity=i["quantity"], price=i["price"],
                     line_total=i["price"] * i["quantity"])
            for i in items
        ],
        total=order["total"], delivery_address=order["address"], placed_at=order["placed_at"],
        minutes_remaining=0 if order["status"] in FINISHED else max(0, round(remaining)),
        can_cancel=order["status"] in CANCELLABLE,
        history=[OrderEvent(status=e["status"], at=e["at"]) for e in events],
    )


async def track(db: asyncpg.Pool, user: dict[str, Any], order_id: str | None = None) -> Order:
    async with db.acquire() as conn, conn.transaction():
        order = await _advance(conn, await _owned(conn, user, order_id))
        return await _describe(conn, order)


async def cancel(db: asyncpg.Pool, user: dict[str, Any], order_id: str) -> Order:
    async with db.acquire() as conn, conn.transaction():
        order = await _advance(conn, await _owned(conn, user, order_id))
        if order["status"] not in CANCELLABLE:
            raise AppError("CANNOT_CANCEL", f"The order is {order['status']} and can no longer be cancelled.", 409)
        order = await conn.fetchrow("UPDATE orders SET status = 'CANCELLED' WHERE id = $1 RETURNING *", order_id)
        await conn.execute(
            "INSERT INTO order_events (order_id, status, at) VALUES ($1, 'CANCELLED', now())", order_id
        )
        return await _describe(conn, order)


async def history(db: asyncpg.Pool, user: dict[str, Any], limit: int = 20) -> list[Order]:
    rows = await db.fetch(
        "SELECT id FROM orders WHERE user_id = $1 ORDER BY placed_at DESC LIMIT $2", user["id"], limit
    )
    return [await track(db, user, r["id"]) for r in rows]
