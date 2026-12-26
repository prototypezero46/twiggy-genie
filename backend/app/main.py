import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

import asyncpg
from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from . import cart as carts
from . import catalog, orders, users
from .config import settings
from .db import migrate_and_seed, open_pool
from .errors import AppError
from .mcp_server import db, mcp
from .models import (
    Cart, EvalProfile, LogIn, Me, Menu, Order, OrderPreview, PlaceOrderResult, ProfileUpdate, SearchResult, SignUp,
    Token,
)

mcp_app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
    # Host checks protect cookie-based local servers. Every request here needs a bearer token.
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.pool = await open_pool(settings.database_url)
    await migrate_and_seed(db.pool)
    simulator = asyncio.create_task(orders.run_simulator(db.pool))
    try:
        async with mcp.session_manager.run():
            yield
    finally:
        simulator.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await simulator
        await db.pool.close()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"]
)


@app.exception_handler(AppError)
async def app_error(_: Request, err: AppError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if err.status == 401 else None
    return JSONResponse({"error": {"code": err.code, "message": err.message}}, err.status, headers)


def pool() -> asyncpg.Pool:
    return db.pool


Db = Annotated[asyncpg.Pool, Depends(pool)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


async def current_user(database: Db, credentials: Credentials) -> dict[str, Any]:
    user = await users.user_for_token(database, credentials.credentials) if credentials else None
    if not user:
        raise AppError("UNAUTHORIZED", "A valid bearer token is required.", 401)
    return user


User = Annotated[dict[str, Any], Depends(current_user)]


def _me(user: dict[str, Any]) -> Me:
    return Me(**{k: user[k] for k in Me.model_fields})


@app.get("/health")
async def health(database: Db) -> dict[str, str]:
    await database.fetchval("SELECT 1")
    return {"status": "ok"}


# --- accounts ---


@app.post("/api/auth/signup", status_code=201)
async def sign_up(body: SignUp, database: Db) -> Token:
    return Token(token=await users.sign_up(database, body))


@app.post("/api/auth/login")
async def log_in(body: LogIn, database: Db) -> Token:
    return Token(token=await users.log_in(database, body.email, body.password))


@app.post("/api/auth/logout", status_code=204)
async def log_out(_: User, database: Db, credentials: Credentials) -> None:
    if credentials:
        await users.revoke_token(database, credentials.credentials)


@app.post("/api/eval/token")
async def eval_token(body: EvalProfile, database: Db) -> Token:
    """Create a fresh user with this profile and return its bearer token. For automated tests."""
    return Token(token=await users.create_eval_user(database, body))


@app.get("/api/me")
async def me(user: User) -> Me:
    return _me(user)


@app.patch("/api/me")
async def update_me(body: ProfileUpdate, user: User, database: Db) -> Me:
    return _me(await users.update_profile(database, user, body))


# --- restaurants ---


class SearchParams(BaseModel):
    query: Annotated[str | None, Field(max_length=100)] = None
    cuisine: str | None = None
    veg_only: bool = False
    max_price: Annotated[int | None, Field(gt=0)] = None
    min_rating: Annotated[float | None, Field(ge=0, le=5)] = None
    max_eta_minutes: Annotated[int | None, Field(gt=0)] = None
    min_spice: Annotated[int | None, Field(ge=0, le=5)] = None
    max_spice: Annotated[int | None, Field(ge=0, le=5)] = None
    exclude_allergens: list[str] = []
    include_closed: bool = False
    sort_by: Literal["rating", "price", "eta"] = "rating"
    limit: Annotated[int, Field(ge=1, le=20)] = 10


@app.get("/api/restaurants")
async def search(params: Annotated[SearchParams, Query()], user: User, database: Db) -> SearchResult:
    return await catalog.search(database, user, **params.model_dump())


@app.get("/api/restaurants/{restaurant_id}/menu")
async def menu(restaurant_id: str, user: User, database: Db) -> Menu:
    return await catalog.menu(database, user, restaurant_id)


# --- cart ---


class CartChange(BaseModel):
    dish_id: str
    quantity: Annotated[int, Field(ge=0, le=carts.MAX_QUANTITY)] = 1
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False


@app.get("/api/cart")
async def view_cart(user: User, database: Db) -> Cart:
    return await carts.view(database, user)


@app.post("/api/cart/items")
async def change_cart(body: CartChange, user: User, database: Db) -> Cart:
    return await carts.add(database, user, body.dish_id, body.quantity, body.mode, body.replace_cart)


@app.delete("/api/cart")
async def clear_cart(user: User, database: Db) -> Cart:
    return await carts.clear(database, user)


# --- orders ---


class PlaceOrder(BaseModel):
    confirmation_id: str


@app.post("/api/orders/preview")
async def preview_order(user: User, database: Db) -> OrderPreview:
    return await orders.preview(database, user)


@app.post("/api/orders")
async def place_order(body: PlaceOrder, user: User, database: Db) -> PlaceOrderResult:
    return await orders.place(database, user, body.confirmation_id)


@app.get("/api/orders")
async def list_orders(user: User, database: Db) -> list[Order]:
    return await orders.history(database, user)


@app.get("/api/orders/{order_id}")
async def track_order(order_id: str, user: User, database: Db) -> Order:
    return await orders.track(database, user, order_id)


@app.post("/api/orders/{order_id}/cancel")
async def cancel_order(order_id: str, user: User, database: Db) -> Order:
    return await orders.cancel(database, user, order_id)


# Last, because it catches every path not matched above. It serves /mcp.
app.mount("/", mcp_app)
