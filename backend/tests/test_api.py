import httpx
import pytest

ACCOUNT = {
    "password": "correct horse", "name": "Asha", "city": "bangalore", "address": "12 MG Road",
    "diet": "non-veg", "allergens": ["Peanuts"], "budget": 400,
}


def test_sign_up_log_in_and_log_out(base_url):
    http = httpx.Client(base_url=base_url)
    assert http.post("/api/auth/signup", json=ACCOUNT | {"email": "Asha@example.com"}).status_code == 201
    assert http.post("/api/auth/signup", json=ACCOUNT | {"email": "asha@example.com"}).status_code == 409
    login = {"email": "asha@example.com", "password": "wrong"}
    assert http.post("/api/auth/login", json=login).status_code == 401
    token = http.post("/api/auth/login", json=login | {"password": "correct horse"}).json()["token"]
    http.headers["Authorization"] = f"Bearer {token}"
    me = http.get("/api/me").json()
    assert (me["city"], me["diet"], me["allergens"], me["budget"]) == ("Bengaluru", "nonveg", ["peanut"], 400)
    assert http.post("/api/auth/logout").status_code == 204
    assert http.get("/api/me").status_code == 401


def test_changing_city_needs_an_address(agent):
    http = agent().http
    assert http.patch("/api/me", json={"city": "Pune"}).status_code == 422
    assert http.patch("/api/me", json={"city": "Pune", "address": "FC Road"}).json()["city"] == "Pune"


@pytest.mark.parametrize("change", [{"diet": "keto"}, {"city": "Paris"}, {"budget": -1}, {"allergens": "peanut"}])
def test_eval_token_rejects_bad_profiles(base_url, change):
    body = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500} | change
    assert httpx.post(f"{base_url}/api/eval/token", json=body).status_code == 422


def test_rest_uses_the_same_rules(agent):
    http = agent("veg", ("peanut",)).http
    menu = http.get("/api/restaurants/R001/menu").json()
    blocked = next(d for d in menu["dishes"] if not d["allowed"])
    response = http.post("/api/cart/items", json={"dish_id": blocked["id"]})
    assert response.status_code == 422 and response.json()["error"]["code"].endswith("_BLOCKED")
    found = http.get("/api/restaurants", params={"cuisine": "chinese", "max_price": 250}).json()
    assert all(d["price"] <= 250 for r in found["restaurants"] for d in r["dishes"])
