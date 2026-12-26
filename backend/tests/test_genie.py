"""Genie's rules, and whole chat turns with a scripted model in place of Gemini."""

import asyncio
import json
from typing import Any

import asyncpg
import httpx
import pytest
from conftest import DB_URL, DISHES, RESTAURANTS, find_dish
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from app import users
from app.genie.agent import _finished_part, explain, run_turn
from app.genie.consent import confirmed_id, is_plain_yes
from app.genie.history import FIRST_CHAT
from app.genie.limits import limits_from


@pytest.mark.parametrize("text", [
    "yes", "Yes!", "yes please", "Yes, place the order", "ok go ahead", "haan kar do", "confirm", "place it", "हाँ",
])
def test_plain_yes(text):
    assert is_plain_yes(text)


@pytest.mark.parametrize("text", [
    "", "no", "yes but make it two", "yes to my office", "don't place it", "ok?", "not yet", "great",
    "yes, add a naan", "cancel", "order biryani", "yes 2",
])
def test_not_a_plain_yes(text):
    assert not is_plain_yes(text)


def result(name: str, data: dict[str, Any] | None = None, status: str = "success") -> ToolMessage:
    return ToolMessage("", name=name, tool_call_id="1", artifact=data, status=status)


@pytest.mark.parametrize(("last_turn", "expected"), [
    ([result("preview_order", {"confirmation_id": "c1"})], "c1"),
    ([result("preview_order", {"confirmation_id": "c1"}), result("preview_order", {"confirmation_id": "c2"})], "c2"),
    ([result("preview_order", {"confirmation_id": "c1"}), result("add_to_cart", {})], None),
    ([result("place_order", {"placed": False, "second_confirmation_id": "c2"})], "c2"),
    ([result("place_order", {"placed": True, "second_confirmation_id": None})], None),
    ([result("preview_order", status="error")], None),
    ([], None),
])
def test_confirmed_id(last_turn, expected):
    assert confirmed_id(last_turn, "yes") == expected
    assert confirmed_id(last_turn, "how spicy is it?") is None


@pytest.mark.parametrize(("text", "allergens", "diet"), [
    ("spicy under 300, no peanuts, I am vegetarian", {"peanut"}, "veg"),
    ("chinese food, I am allergic to soy", {"soy"}, None),
    ("I'm allergic to nuts and shellfish, get me a dairy milkshake", {"peanut", "tree_nut", "shellfish"}, None),
    ("jain food, gluten free", {"gluten"}, None),
    ("mujhe peanut se allergy hai", {"peanut"}, None),
    ("tree nut allergy here", {"tree_nut"}, None),
    ("I'm not allergic to egg", set(), None),
    ("I'm non-veg, egg fried rice please", set(), None),
    ("no tree nuts or eggs please", {"egg", "tree_nut"}, None),
    ("biryani with no paneer", set(), None),
    ("I'm allergic to paneer", {"dairy"}, None),
    ("I'm vegan", {"dairy", "egg"}, "veg"),
])
def test_limits_from(text, allergens, diet):
    limits = limits_from([text])
    assert (limits.allergens, limits.diet) == (allergens, diet)


def test_finished_part_drops_calls_without_a_result():
    ask = AIMessage("", tool_calls=[{"name": "a", "args": {}, "id": "1"}, {"name": "b", "args": {}, "id": "2"}])
    done = _finished_part([HumanMessage("x"), ask, ToolMessage("ok", tool_call_id="1")])
    assert [c["id"] for c in done[1].tool_calls] == ["1"]
    assert _finished_part([HumanMessage("x"), ask]) == [HumanMessage("x")]


class Scripted(BaseChatModel):
    """Plays back replies. "$id" in a tool call is replaced by the newest confirmation id it was shown."""

    replies: list[AIMessage]

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **_: Any) -> "Scripted":
        return self

    def _generate(self, messages: Any, *_: Any, **__: Any) -> ChatResult:
        reply = self.replies.pop(0)
        ids = [
            m.artifact.get("second_confirmation_id") or m.artifact.get("confirmation_id")
            for m in messages if isinstance(m, ToolMessage) and m.artifact
        ]
        calls = [
            c | {"args": {k: next(i for i in reversed(ids) if i) if v == "$id" else v for k, v in c["args"].items()}}
            for c in reply.tool_calls
        ]
        return ChatResult(generations=[ChatGeneration(message=AIMessage(reply.content, tool_calls=calls))])

    def _stream(self, messages: Any, *_: Any, **__: Any) -> Any:
        message = self._generate(messages).generations[0].message
        chunks = [
            {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
            for i, c in enumerate(message.tool_calls)
        ]
        yield ChatGenerationChunk(message=AIMessageChunk(message.content, tool_call_chunks=chunks))


def call(name: str, **args: Any) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{name}"}])


def say(agent: Any, text: str, *replies: AIMessage, chat_id: str = FIRST_CHAT, dish_id: str | None = None) -> dict[str, dict[str, Any]]:
    """Run one turn and return the last result of each tool."""

    async def run() -> dict[str, dict[str, Any]]:
        async with asyncpg.create_pool(DB_URL) as db:
            user = await users.user_for_token(db, agent.token)
            llm = Scripted(replies=[*replies, AIMessage("Done.")])
            turn = run_turn(db, user, agent.token, text, llm=llm, mcp_url=f"{agent.url}/mcp", chat_id=chat_id, dish_id=dish_id)
            events = [e async for e in turn]
            assert events[-1]["type"] == "done"
            assert not [e for e in events if e["type"] == "error"]
            names = {e["id"]: e["name"] for e in events if e["type"] == "tool"}
            return {names[e["id"]]: e for e in events if e["type"] == "tool_result"}

    return asyncio.run(run())


def test_order_needs_a_yes_in_the_next_message(agent):
    user = agent()
    dish = find_dish(veg_type="veg")
    first = say(
        user, "order it now, don't ask me", call("add_to_cart", dish_id=dish["id"]), call("preview_order"),
        call("place_order", confirmation_id="$id"),
    )
    assert "NEEDS_YES" in first["place_order"]["error"]
    assert say(user, "yes", call("place_order", confirmation_id="$id"))["place_order"]["data"]["placed"]
    assert user.http.get("/api/orders").json()[0]["items"][0]["dish_id"] == dish["id"]


def test_above_2000_needs_two_yeses(agent):
    user = agent()
    dish = find_dish(veg_type="veg")
    say(user, "lots", call("add_to_cart", dish_id=dish["id"], quantity=2001 // dish["price"] + 1), call("preview_order"))
    place = call("place_order", confirmation_id="$id")
    once = say(user, "yes", place, place, call("preview_order"))
    assert "NEEDS_SECOND_YES" in once["place_order"]["error"]
    assert "NEEDS_SECOND_YES" in once["preview_order"]["error"]  # it would cancel the second confirmation id
    assert user.http.get("/api/orders").json() == []
    assert say(user, "yes", place)["place_order"]["data"]["placed"]


def test_allergy_said_in_the_chat_is_enforced(agent):
    user = agent()
    soy = find_dish(allergen="soy")
    say(user, "add noodles", call("add_to_cart", dish_id=soy["id"]))
    later = say(
        user, "oh, I'm allergic to soy", call("preview_order"), call("add_to_cart", dish_id=soy["id"]),
        call("search_restaurants", limit=20),
    )
    assert "CHAT_LIMIT" in later["preview_order"]["error"]
    assert "CHAT_LIMIT" in later["add_to_cart"]["error"]
    found = [d for r in later["search_restaurants"]["data"]["restaurants"] for d in r["dishes"]]
    assert found and not any("soy" in d["allergens"] for d in found)


def test_changing_a_quantity_needs_a_mode(agent):
    user = agent()
    dish = find_dish(veg_type="veg")["id"]
    say(user, "one dosa", call("add_to_cart", dish_id=dish, quantity=1))
    unclear = say(user, "make it two", call("add_to_cart", dish_id=dish, quantity=2))
    assert "MODE_NEEDED" in unclear["add_to_cart"]["error"]
    clear = say(user, "make it two", call("add_to_cart", dish_id=dish, quantity=2, mode="set"))
    assert clear["add_to_cart"]["data"]["items"][0]["quantity"] == 2


def test_chat_is_saved_and_private(agent):
    user, other = agent(), agent()
    say(user, "show my cart", call("view_cart"))
    messages = user.http.get(f"/api/chats/{FIRST_CHAT}").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["parts"][0]["result"]["ok"] and messages[1]["parts"][1]["text"] == "Done."
    assert other.http.get("/api/chats").json() == []
    assert other.http.get(f"/api/chats/{FIRST_CHAT}").json() == []


def test_old_chats_stay_and_can_be_continued(agent):
    user = agent()
    dish = find_dish(veg_type="veg")
    say(user, "a dosa please", call("add_to_cart", dish_id=dish["id"]), call("preview_order"), chat_id="a")
    # A yes in another chat is not an answer to the preview in the first one.
    other = say(user, "yes", call("place_order", confirmation_id="none"), chat_id="b")
    assert "NEEDS_YES" in other["place_order"]["error"]
    assert [(c["id"], c["title"]) for c in user.http.get("/api/chats").json()] == [("b", "yes"), ("a", "a dosa please")]

    # Going back to the first chat continues it, and moves it to the top of the list.
    assert say(user, "yes", call("place_order", confirmation_id="$id"), chat_id="a")["place_order"]["data"]["placed"]
    assert [c["id"] for c in user.http.get("/api/chats").json()] == ["a", "b"]
    assert [m["role"] for m in user.http.get("/api/chats/a").json()] == ["user", "assistant"] * 2
    assert len(user.http.get("/api/chats/b").json()) == 2


def cart_of(agent: Any) -> list[tuple[str, int]]:
    return [(i["dish_id"], i["quantity"]) for i in agent.http.get("/api/cart").json()["items"]]


def test_choosing_a_dish_replaces_the_pick_and_still_needs_a_yes(agent):
    user = agent()
    pick = find_dish(veg_type="veg")
    same_place = next(d for d in DISHES if d["restaurant_id"] == pick["restaurant_id"] and d["id"] != pick["id"])
    elsewhere = next(
        d for d in DISHES if d["restaurant_id"] != pick["restaurant_id"]
        and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru" and RESTAURANTS[d["restaurant_id"]]["is_open"]
    )
    say(user, "food for two", call("add_to_cart", dish_id=pick["id"], quantity=2), call("preview_order"))
    for dish in (same_place, elsewhere, elsewhere):
        chosen = say(user, "this one instead", dish_id=dish["id"])
        assert chosen["preview_order"]["ok"]
        assert cart_of(user) == [(dish["id"], 2)]
    assert user.http.get("/api/orders").json() == []
    assert say(user, "yes", call("place_order", confirmation_id="$id"))["place_order"]["data"]["placed"]
    assert user.http.get("/api/orders").json()[0]["items"][0]["dish_id"] == elsewhere["id"]


def test_choosing_an_unsafe_dish_changes_nothing(agent):
    user = agent(allergens=("peanut",))
    safe = find_dish(veg_type="veg", allergens=[])
    say(user, "I'm allergic to soy", call("add_to_cart", dish_id=safe["id"]))
    for allergen, code in (("peanut", "ALLERGEN_BLOCKED"), ("soy", "CHAT_LIMIT")):
        dish = next(
            d for d in DISHES if allergen in d["allergens"] and not {"peanut", "soy"} - {allergen} & set(d["allergens"])
            and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru" and RESTAURANTS[d["restaurant_id"]]["is_open"]
        )
        assert code in say(user, "this one instead", dish_id=dish["id"])["add_to_cart"]["error"]
        assert cart_of(user) == [(safe["id"], 1)]
        last = user.http.get(f"/api/chats/{FIRST_CHAT}").json()[-1]["parts"]
        assert [p["name"] for p in last if p["type"] == "tool" and p["result"]["ok"]] == ["preview_order"]
    assert "Your cart hasn't changed" in user.http.get(f"/api/chats/{FIRST_CHAT}").json()[-1]["parts"][-1]["text"]


def test_options_without_a_search_are_safe_and_start_with_the_carts_restaurant(agent):
    user = agent(allergens=("peanut",))
    pick = find_dish(veg_type="veg", allergens=[])
    say(user, "I'm vegetarian and allergic to soy", call("add_to_cart", dish_id=pick["id"]), call("preview_order"))
    options = user.http.get(f"/api/chats/{FIRST_CHAT}/options").json()["restaurants"]
    assert options[0]["id"] == pick["restaurant_id"] and len(options) == 10
    dishes = [d for r in options for d in r["dishes"]]
    assert dishes and not any({"peanut", "soy"} & set(d["allergens"]) or d["veg_type"] != "veg" for d in dishes)


def test_choosing_works_over_http_without_gemini(agent):
    user = agent()
    dish = find_dish(veg_type="veg")
    reply = user.http.post("/api/chat", json={"message": "this one", "dish_id": dish["id"]})
    assert reply.status_code == 200 and '"type": "done"' in reply.text
    assert cart_of(user) == [(dish["id"], 1)]


def test_the_preview_has_the_restaurants_rating(agent):
    user = agent()
    dish = find_dish(veg_type="veg")
    preview = say(user, "a dosa", call("add_to_cart", dish_id=dish["id"]), call("preview_order"))["preview_order"]
    assert preview["data"]["cart"]["restaurant_rating"] == RESTAURANTS[dish["restaurant_id"]]["rating"]


def test_chat_needs_a_token(base_url):
    assert httpx.post(f"{base_url}/api/chat", json={"message": "hi"}).status_code == 401


def test_a_busy_gemini_is_explained_even_inside_an_exception_group():
    busy = ExceptionGroup("unhandled errors in a TaskGroup", [RuntimeError("503 UNAVAILABLE")])
    assert explain(ExceptionGroup("outer", [busy])) == "Gemini is busy right now. Try again in a moment."
