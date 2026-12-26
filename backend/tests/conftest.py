"""Runs the real server against TEST_DATABASE_URL and talks to it over HTTP. The database is wiped first."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

BACKEND = Path(__file__).parent.parent
DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/twiggy_test")

DISHES = json.loads((BACKEND / "data/dishes.json").read_text(encoding="utf-8"))
RESTAURANTS = {r["id"]: r for r in json.loads((BACKEND / "data/restaurants.json").read_text(encoding="utf-8"))}


def sql(query: str, *args: Any) -> list[asyncpg.Record]:
    async def run() -> list[asyncpg.Record]:
        conn = await asyncpg.connect(DB_URL)
        try:
            return await conn.fetch(query, *args)
        finally:
            await conn.close()

    return asyncio.run(run())


@pytest.fixture(scope="session")
def base_url() -> Iterator[str]:
    assert "test" in DB_URL.rsplit("/", 1)[-1], "TEST_DATABASE_URL must name a test database, because it is wiped"
    sql("DROP SCHEMA public CASCADE")
    sql("CREATE SCHEMA public")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND, env=os.environ | {"DATABASE_URL": DB_URL, "SIM_SPEED": "10"},
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            assert server.poll() is None, "the server stopped during startup"
            try:
                httpx.get(f"{url}/health").raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise RuntimeError("the server did not start")
        yield url
    finally:
        server.terminate()
        server.wait(10)


class ToolFailed(Exception):
    pass


class Agent:
    """One signed-in user, calling tools through the official MCP client."""

    def __init__(self, url: str, token: str):
        self.url, self.token = url, token
        self.http = httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"})

    async def session(self, *calls: tuple[str, dict[str, Any]]) -> list[Any]:
        async with create_mcp_http_client(headers={"Authorization": f"Bearer {self.token}"}) as http:
            async with Client(streamable_http_client(f"{self.url}/mcp", http_client=http)) as client:
                return [await client.call_tool(name, args) for name, args in calls]

    def call(self, name: str, **args: Any) -> dict[str, Any]:
        result = asyncio.run(self.session((name, args)))[0]
        if result.is_error:
            raise ToolFailed(result.content[0].text)
        assert result.structured_content is not None
        return result.structured_content

    def list_tools(self) -> list[Any]:
        async def run() -> list[Any]:
            async with create_mcp_http_client(headers={"Authorization": f"Bearer {self.token}"}) as http:
                async with Client(streamable_http_client(f"{self.url}/mcp", http_client=http)) as client:
                    return (await client.list_tools()).tools

        return asyncio.run(run())


@pytest.fixture
def agent(base_url: str):
    def make(diet: str = "nonveg", allergens: tuple[str, ...] = (), city: str = "Bengaluru", budget: int = 500) -> Agent:
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        response = httpx.post(f"{base_url}/api/eval/token", json=body)
        response.raise_for_status()
        return Agent(base_url, response.json()["token"])

    return make


def find_dish(city: str = "Bengaluru", is_open: bool = True, **want: Any) -> dict[str, Any]:
    """The first dish in the dataset with these fields. `allergen` means it contains that allergen."""
    allergen = want.pop("allergen", None)
    return next(
        d for d in DISHES
        if RESTAURANTS[d["restaurant_id"]]["city"] == city and RESTAURANTS[d["restaurant_id"]]["is_open"] == is_open
        and (allergen is None or allergen in d["allergens"]) and all(d[k] == v for k, v in want.items())
    )
