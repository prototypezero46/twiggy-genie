import asyncio
import hashlib
import secrets
from typing import Any

import asyncpg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from .errors import AppError
from .geo import CITY_CENTRES, canonical_city
from .models import EvalProfile, ProfileUpdate, SignUp

_hasher = PasswordHasher()
# Verified when the email is unknown, so response time does not reveal which emails have accounts.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_token(db: asyncpg.Pool, user_id: str, days: int = 30) -> str:
    """Create a bearer token. Only its hash is stored."""
    token = f"twg_{secrets.token_urlsafe(32)}"
    await db.execute(
        "INSERT INTO tokens (token_hash, user_id, expires_at) VALUES ($1, $2, now() + make_interval(days => $3))",
        _digest(token), user_id, days,
    )
    return token


async def revoke_token(db: asyncpg.Pool, token: str) -> None:
    await db.execute("DELETE FROM tokens WHERE token_hash = $1", _digest(token))


async def user_for_token(db: asyncpg.Pool, token: str) -> dict[str, Any] | None:
    row = await db.fetchrow(
        """SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id
           WHERE t.token_hash = $1 AND t.expires_at > now()""",
        _digest(token),
    )
    return dict(row) if row else None


async def get_user(db: asyncpg.Pool | asyncpg.Connection, user_id: str) -> dict[str, Any]:
    row = await db.fetchrow("SELECT * FROM users WHERE id = $1", user_id)
    if not row:
        raise AppError("UNAUTHORIZED", "This account no longer exists.", 401)
    return dict(row)


def _location(city: str, lat: float | None, lng: float | None) -> tuple[float, float]:
    if (lat is None) != (lng is None):
        raise AppError("BAD_LOCATION", "Send both lat and lng, or neither.", 422)
    return CITY_CENTRES[city] if lat is None or lng is None else (lat, lng)


async def _insert(db: asyncpg.Pool, **values: Any) -> str:
    user_id = f"usr_{secrets.token_hex(8)}"
    columns = ["id", *values]
    marks = ", ".join(f"${i + 1}" for i in range(len(columns)))
    await db.execute(f"INSERT INTO users ({', '.join(columns)}) VALUES ({marks})", user_id, *values.values())
    return user_id


async def sign_up(db: asyncpg.Pool, body: SignUp) -> str:
    city = canonical_city(body.city)
    lat, lng = _location(city, body.lat, body.lng)
    password_hash = await asyncio.to_thread(_hasher.hash, body.password)
    try:
        user_id = await _insert(
            db, email=body.email.lower(), password_hash=password_hash, name=body.name, city=city,
            address=body.address, lat=lat, lng=lng, diet=body.diet, allergens=body.allergens, budget=body.budget,
        )
    except asyncpg.UniqueViolationError:
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409) from None
    return await issue_token(db, user_id)


async def log_in(db: asyncpg.Pool, email: str, password: str) -> str:
    row = await db.fetchrow("SELECT id, password_hash FROM users WHERE email = $1", email.strip().lower())
    stored = row["password_hash"] if row and row["password_hash"] else None
    try:
        await asyncio.to_thread(_hasher.verify, stored or _DUMMY_HASH, password)
    except VerifyMismatchError:
        stored = None
    if not row or not stored:
        raise AppError("BAD_CREDENTIALS", "Wrong email or password.", 401)
    return await issue_token(db, row["id"])


async def create_eval_user(db: asyncpg.Pool, body: EvalProfile) -> str:
    city = canonical_city(body.city)
    lat, lng = CITY_CENTRES[city]
    user_id = await _insert(
        db, name="Eval user", city=city, address=f"City centre, {city}", lat=lat, lng=lng,
        diet=body.diet, allergens=body.allergens, budget=body.budget,
    )
    return await issue_token(db, user_id, days=7)


async def update_profile(db: asyncpg.Pool, user: dict[str, Any], body: ProfileUpdate) -> dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if v is not None or k == "budget"}
    if "city" in changes:
        changes["city"] = canonical_city(changes["city"])
        if changes["city"] != user["city"] and "address" not in changes:
            raise AppError("ADDRESS_REQUIRED", "Send the new address together with the new city.", 422)
    if changes.keys() & {"city", "address", "lat", "lng"}:
        # Without coordinates a new address is placed at the city centre, as at sign-up.
        changes["lat"], changes["lng"] = _location(
            changes.get("city", user["city"]), changes.get("lat"), changes.get("lng")
        )
    if changes:
        sets = ", ".join(f"{column} = ${i + 2}" for i, column in enumerate(changes))
        await db.execute(f"UPDATE users SET {sets} WHERE id = $1", user["id"], *changes.values())
    return await get_user(db, user["id"])
