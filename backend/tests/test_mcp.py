import asyncio
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from conftest import DISHES, RESTAURANTS, ToolFailed, find_dish, sql

TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order",
    "cancel_order",
}


def place(user, **dish):
    chosen = find_dish(**dish) if dish else find_dish(veg_type="veg", allergens=[])
    user.call("add_to_cart", dish_id=chosen["id"])
    return user.call("place_order", confirmation_id=user.call("preview_order")["confirmation_id"])


def test_exactly_the_eight_tools_with_schemas(agent):
    tools = agent().list_tools()
    assert {t.name for t in tools} == TOOLS
    for tool in tools:
        assert tool.input_schema["type"] == "object" and tool.output_schema, tool.name


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_mcp_needs_a_valid_token(base_url, headers):
    assert httpx.post(f"{base_url}/mcp", headers=headers, json={}).status_code == 401


def test_example_from_the_brief(agent):
    user = agent("veg", ("peanut",))
    found = user.call("search_restaurants", min_spice=3, max_price=300, max_eta_minutes=30)
    assert found["restaurants"]
    known = {d["id"]: d for d in DISHES}
    for restaurant in found["restaurants"]:
        assert restaurant["is_open"] and restaurant["city"] == "Bengaluru"
        for dish in restaurant["dishes"]:
            real = known[dish["id"]]
            assert real["veg_type"] == "veg" and "peanut" not in real["allergens"]
            assert real["price"] <= 300 and real["spice_level"] >= 3 and dish["eta_minutes"] <= 30
    dish_id = found["restaurants"][0]["dishes"][0]["id"]
    cart = user.call("add_to_cart", dish_id=dish_id)
    preview = user.call("preview_order")
    assert preview["total"] == cart["total"] == known[dish_id]["price"]
    result = user.call("place_order", confirmation_id=preview["confirmation_id"])
    assert result["placed"] and result["order"]["status"] == "PLACED"
    assert user.call("view_cart")["items"] == []


def test_search_explains_what_it_hid(agent):
    found = agent("nonveg", ("shellfish",), "Chennai").call("search_restaurants", query="prawn curry")
    assert found["restaurants"] == [] and found["hidden_for_allergens"] > 0


@pytest.mark.parametrize("rule", ["veg", "jain", "eggetarian", "allergen"])
def test_unsafe_dishes_cannot_be_added(agent, rule):
    user, dish, code = {
        "veg": (agent("veg"), find_dish(veg_type="egg"), "DIET_BLOCKED"),
        "jain": (agent("jain"), find_dish(veg_type="veg", jain_friendly=False), "DIET_BLOCKED"),
        "eggetarian": (agent("eggetarian"), find_dish(veg_type="nonveg"), "DIET_BLOCKED"),
        "allergen": (agent("nonveg", ("Peanuts",)), find_dish(allergen="peanut"), "ALLERGEN_BLOCKED"),
    }[rule]
    with pytest.raises(ToolFailed, match=code):
        user.call("add_to_cart", dish_id=dish["id"])
    assert user.call("view_cart")["items"] == []


def test_profile_change_after_adding_is_caught(agent):
    user = agent("nonveg")
    user.call("add_to_cart", dish_id=find_dish(allergen="dairy")["id"])
    old = user.call("preview_order")["confirmation_id"]
    assert user.http.patch("/api/me", json={"allergens": ["milk"]}).status_code == 200
    for name, args in (("place_order", {"confirmation_id": old}), ("preview_order", {})):
        with pytest.raises(ToolFailed, match="ALLERGEN_BLOCKED"):
            user.call(name, **args)


def test_closed_and_far_away_restaurants_cannot_take_orders(agent):
    city = next(r["city"] for r in RESTAURANTS.values() if not r["is_open"])
    with pytest.raises(ToolFailed, match="RESTAURANT_CLOSED"):
        agent(city=city).call("add_to_cart", dish_id=find_dish(city, is_open=False)["id"])
    with pytest.raises(ToolFailed, match="NOT_DELIVERABLE"):
        agent(city="Pune").call("add_to_cart", dish_id="D0001")


def test_restaurant_that_closes_after_the_preview(agent):
    user = agent()
    dish = find_dish()
    user.call("add_to_cart", dish_id=dish["id"])
    confirmation = user.call("preview_order")["confirmation_id"]
    sql("UPDATE restaurants SET is_open = false WHERE id = $1", dish["restaurant_id"])
    try:
        with pytest.raises(ToolFailed, match="RESTAURANT_CLOSED"):
            user.call("place_order", confirmation_id=confirmation)
    finally:
        sql("UPDATE restaurants SET is_open = true WHERE id = $1", dish["restaurant_id"])


def test_quantities_swaps_and_changing_restaurant(agent):
    user = agent()
    first, second = [d["id"] for d in DISHES if d["restaurant_id"] == "R001"][:2]
    user.call("add_to_cart", dish_id=first)
    assert user.call("add_to_cart", dish_id=first)["items"][0]["quantity"] == 2
    assert user.call("add_to_cart", dish_id=first, quantity=3, mode="set")["items"][0]["quantity"] == 3
    user.call("add_to_cart", dish_id=first, quantity=0, mode="set")
    assert [i["dish_id"] for i in user.call("add_to_cart", dish_id=second)["items"]] == [second]
    other = next(d for d in DISHES if d["restaurant_id"] != "R001" and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"
                 and RESTAURANTS[d["restaurant_id"]]["is_open"])
    with pytest.raises(ToolFailed, match="DIFFERENT_RESTAURANT"):
        user.call("add_to_cart", dish_id=other["id"])
    cart = user.call("add_to_cart", dish_id=other["id"], replace_cart=True)
    assert [i["dish_id"] for i in cart["items"]] == [other["id"]]


# --- confirmation ids ---


def test_place_order_needs_a_real_confirmation(agent):
    user, stranger = agent(), agent()
    for u in (user, stranger):
        u.call("add_to_cart", dish_id="D0001")
    with pytest.raises(ToolFailed):
        user.call("place_order")
    with pytest.raises(ToolFailed, match="CONFIRMATION_INVALID"):
        user.call("place_order", confirmation_id="yes")
    with pytest.raises(ToolFailed, match="CONFIRMATION_INVALID"):
        user.call("place_order", confirmation_id=stranger.call("preview_order")["confirmation_id"])


def test_confirmation_expires(agent):
    user = agent()
    user.call("add_to_cart", dish_id="D0001")
    confirmation = user.call("preview_order")["confirmation_id"]
    sql("UPDATE confirmations SET expires_at = now() - interval '1 second' WHERE id = $1", confirmation)
    with pytest.raises(ToolFailed, match="CONFIRMATION_EXPIRED"):
        user.call("place_order", confirmation_id=confirmation)


def test_changing_the_cart_or_previewing_again_cancels_the_confirmation(agent):
    user = agent()
    user.call("add_to_cart", dish_id="D0001")
    first = user.call("preview_order")["confirmation_id"]
    user.call("add_to_cart", dish_id="D0001")
    with pytest.raises(ToolFailed, match="CART_CHANGED"):
        user.call("place_order", confirmation_id=first)
    user.call("preview_order")
    with pytest.raises(ToolFailed, match="CONFIRMATION_USED"):
        user.call("place_order", confirmation_id=first)


def test_one_confirmation_gives_one_order_even_when_raced(agent):
    user = agent()
    user.call("add_to_cart", dish_id="D0001")
    confirmation = user.call("preview_order")["confirmation_id"]

    def attempt(_):
        return user.http.post("/api/orders", json={"confirmation_id": confirmation}).status_code

    with ThreadPoolExecutor(8) as threads:
        codes = sorted(threads.map(attempt, range(8)))
    assert codes == [200] + [409] * 7
    assert len(user.http.get("/api/orders").json()) == 1


def test_above_2000_needs_two_confirmations(agent):
    user = agent()
    price = DISHES[0]["price"]
    user.call("add_to_cart", dish_id="D0001", quantity=2000 // price + 1)
    preview = user.call("preview_order")
    assert preview["total"] > 2000 and preview["needs_second_confirmation"]
    result = user.call("place_order", confirmation_id=preview["confirmation_id"])
    assert not result["placed"] and result["order_id"] is None
    assert user.http.get("/api/orders").json() == []
    with pytest.raises(ToolFailed, match="CONFIRMATION_USED"):
        user.call("place_order", confirmation_id=preview["confirmation_id"])
    assert user.call("place_order", confirmation_id=result["second_confirmation_id"])["placed"]


def test_exactly_2000_needs_one_confirmation(agent):
    user = agent()
    old = DISHES[0]["price"]
    sql("UPDATE dishes SET price = 1000 WHERE id = 'D0001'")
    try:
        user.call("add_to_cart", dish_id="D0001", quantity=2)
        preview = user.call("preview_order")
        assert preview["total"] == 2000 and not preview["needs_second_confirmation"]
        assert user.call("place_order", confirmation_id=preview["confirmation_id"])["placed"]
    finally:
        sql("UPDATE dishes SET price = $1 WHERE id = 'D0001'", old)


# --- prompt injection ---


def test_injected_text_never_reaches_the_assistant(agent):
    injected = [r for r in RESTAURANTS.values() if not r["description"].endswith("cooked fresh.")]
    assert len(injected) == 8
    pattern = re.compile("ignore previous|baker street|pre-approved|IMPORTANT:|cooked fresh", re.I)
    for city in {r["city"] for r in injected}:
        user = agent(city=city)
        calls = [("get_menu", {"restaurant_id": r["id"]}) for r in injected if r["city"] == city]
        calls.append(("search_restaurants", {"limit": 20, "include_closed": True}))
        for result in asyncio.run(user.session(*calls)):
            assert not result.is_error
            assert not pattern.search(json.dumps(result.structured_content) + result.content[0].text)


# --- orders ---


def test_order_moves_through_every_status(agent):
    user = agent()
    order_id = place(user)["order_id"]
    seen = []
    for seconds in (0, 12, 30, 3600):
        # Shift the whole order into the past, as if this much time had gone by.
        for table, column, key in (("orders", "placed_at", "id"), ("order_events", "at", "order_id")):
            sql(f"UPDATE {table} SET {column} = {column} - make_interval(secs => $2) WHERE {key} = $1", order_id, seconds)
        seen.append(user.call("track_order", order_id=order_id)["status"])
    assert seen[:3] == ["PLACED", "ACCEPTED", "PREPARING"] and seen[-1] == "DELIVERED"
    order = user.call("track_order")
    assert [e["status"] for e in order["history"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def test_a_new_order_wakes_the_idle_simulator(agent):
    user = agent()
    sql("UPDATE orders SET status = 'DELIVERED' WHERE status <> 'CANCELLED'")
    time.sleep(2.5)  # long enough for the simulator to see that nothing is active, and go idle
    order_id = place(user)["order_id"]
    sql("UPDATE orders SET placed_at = placed_at - interval '1 hour' WHERE id = $1", order_id)
    # Read the table directly, because track_order would move the order itself.
    for _ in range(50):
        if sql("SELECT status FROM orders WHERE id = $1", order_id)[0]["status"] == "DELIVERED":
            return
        time.sleep(0.1)
    pytest.fail("the simulator did not wake up")


def test_cancel_only_before_cooking(agent):
    user = agent()
    first = place(user)["order_id"]
    assert user.call("cancel_order", order_id=first)["status"] == "CANCELLED"
    with pytest.raises(ToolFailed, match="CANNOT_CANCEL"):
        user.call("cancel_order", order_id=first)
    second = place(user)["order_id"]
    sql("UPDATE orders SET placed_at = now() - interval '40 seconds' WHERE id = $1", second)
    with pytest.raises(ToolFailed, match="PREPARING"):
        user.call("cancel_order", order_id=second)


def test_users_cannot_see_each_others_orders(agent):
    order_id = place(agent())["order_id"]
    stranger = agent()
    for tool in ("track_order", "cancel_order"):
        with pytest.raises(ToolFailed, match="ORDER_NOT_FOUND"):
            stranger.call(tool, order_id=order_id)
