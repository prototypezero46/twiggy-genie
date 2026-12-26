"""What hosting on Vercel relies on. These run the app inside the test, so its own parts can be swapped and inspected."""

import asyncio
import json
import time
from types import SimpleNamespace

import httpx2
from conftest import DB_URL, find_dish
from langchain_core.messages import AIMessage
from test_genie import Scripted, call

from app import db as database
from app import main
from app.config import Settings
from app.genie import routes


def test_genie_without_a_public_address_and_after_a_pause(base_url, monkeypatch):
    settings = Settings(database_url=DB_URL, gemini_api_key="unused", run_simulator=False)
    dish = find_dish(veg_type="veg", allergens=[])["id"]
    replies = [call("add_to_cart", dish_id=dish), call("preview_order"), AIMessage("Shall I place it?")]
    monkeypatch.setattr(main, "settings", settings)
    monkeypatch.setattr(routes, "settings", settings)
    monkeypatch.setattr(routes, "gemini", lambda: Scripted(replies=replies))

    async def run() -> None:
        transport = httpx2.ASGITransport(app=main.app)
        async with main.lifespan(main.app), httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
            profile = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
            token = (await http.post("/api/eval/token", json=profile)).json()["token"]
            http.headers["Authorization"] = f"Bearer {token}"
            answer = await http.post("/api/chat", json={"message": "a dosa"})
            events = [json.loads(line[6:]) for line in answer.text.split("\n\n") if line]
            assert [e["ok"] for e in events if e["type"] == "tool_result"] == [True, True]

            preview = (await http.post("/api/orders/preview")).json()
            order = (await http.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})).json()
            await main.db.pool.execute(
                "UPDATE orders SET placed_at = placed_at - interval '1 hour' WHERE id = $1", order["order_id"]
            )
            assert (await http.get("/api/orders")).json()[0]["status"] == "DELIVERED"  # with no simulator running

            before = await main.db.pool.fetchval("SELECT pg_backend_pid()")
            assert (await http.get("/api/cart")).json()["items"] == []
            assert await main.db.pool.fetchval("SELECT pg_backend_pid()") == before
            monkeypatch.setattr(database, "time", SimpleNamespace(time=lambda: time.time() + 120))
            assert (await http.get("/api/cart")).status_code == 200
            assert await main.db.pool.fetchval("SELECT pg_backend_pid()") != before

    asyncio.run(run())
