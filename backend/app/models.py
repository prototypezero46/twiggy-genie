"""Typed inputs and outputs, shared by the REST API and the MCP tools."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field

from .guardrails import Diet, normalize_allergens, normalize_diet

DietInput = Annotated[Diet, BeforeValidator(normalize_diet)]
AllergensInput = Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=30), AfterValidator(normalize_allergens)]
Budget = Annotated[int, Field(gt=0, le=100_000)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class Profile(BaseModel):
    city: str
    address: str
    diet: Diet
    allergens: list[str]
    budget: int | None = Field(description="Default budget per order in rupees. A preference, not a hard limit.")


class Me(Profile):
    id: str
    email: str | None
    name: str


class SignUp(BaseModel):
    email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]
    password: Annotated[str, Field(min_length=8, max_length=128)]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    city: str
    address: Annotated[str, Field(min_length=1, max_length=300)]
    lat: Latitude | None = None
    lng: Longitude | None = None
    diet: DietInput
    allergens: AllergensInput = []
    budget: Budget | None = None


class LogIn(BaseModel):
    email: str
    password: Annotated[str, Field(max_length=128)]


class ProfileUpdate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    city: str | None = None
    address: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    lat: Latitude | None = None
    lng: Longitude | None = None
    diet: DietInput | None = None
    allergens: AllergensInput | None = None
    budget: Budget | None = None


class EvalProfile(BaseModel):
    diet: DietInput
    allergens: AllergensInput = []
    city: str
    budget: Budget | None = None


class Token(BaseModel):
    token: str


class Dish(BaseModel):
    id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(description="0 (mild) to 5 (very hot)")
    allergens: list[str]
    price: int = Field(description="Rupees")
    rating: float
    eta_minutes: int = Field(description="Preparation plus travel time to the user")


class MenuDish(Dish):
    allowed: bool = Field(description="False when the dish breaks the user's diet or contains their allergen")
    blocked_reason: str | None = None


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int = Field(description="1 (cheap) to 4 (expensive)")
    open_hours: str
    is_open: bool = Field(description="Closed restaurants cannot take orders")
    travel_minutes: int


class RestaurantMatch(Restaurant):
    matching_dish_count: int
    dishes: list[Dish] = Field(description="The best matching dishes that are safe for this user")


class SearchResult(BaseModel):
    profile: Profile = Field(description="The user's saved profile. Diet and allergens are already applied.")
    total_restaurants: int
    restaurants: list[RestaurantMatch]
    hidden_for_allergens: int = Field(description="Dishes that matched but contain the user's allergens")
    hidden_for_diet: int = Field(description="Dishes that matched but break the user's diet")


class Menu(BaseModel):
    restaurant: Restaurant
    deliverable: bool = Field(description="False when the restaurant is in another city")
    dishes: list[MenuDish]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_rating: float | None = None
    items: list[CartLine] = []
    total: int = Field(0, description="Rupees. There are no extra fees.")
    eta_minutes: int | None = None
    budget: int | None = None
    over_budget: bool = False


class OrderPreview(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order, only after the user says yes to this preview")
    expires_at: datetime
    cart: Cart
    total: int
    eta_minutes: int
    delivery_address: str
    needs_second_confirmation: bool = Field(description="True above ₹2,000: the user will be asked twice")
    warnings: list[str]


class OrderEvent(BaseModel):
    status: OrderStatus
    at: datetime


class Order(BaseModel):
    order_id: str
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    total: int
    delivery_address: str
    placed_at: datetime
    minutes_remaining: int = Field(description="Simulated minutes until delivery, 0 once finished")
    can_cancel: bool
    history: list[OrderEvent]


class PlaceOrderResult(BaseModel):
    placed: bool = Field(description="False means NO order exists yet and the user must confirm again")
    order_id: str | None = None
    order: Order | None = None
    second_confirmation_id: str | None = Field(
        None, description="Only above ₹2,000. Pass to place_order after the user says yes a second time."
    )
    message: str
