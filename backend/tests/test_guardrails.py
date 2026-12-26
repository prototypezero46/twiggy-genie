import pytest
from app.guardrails import allergen_conflicts, blocked_reason, normalize_allergens

from conftest import DISHES

FITS = {
    "nonveg": lambda d: True,
    "eggetarian": lambda d: d["veg_type"] != "nonveg",
    "veg": lambda d: d["veg_type"] == "veg",
    "jain": lambda d: d["veg_type"] == "veg" and d["jain_friendly"],
}


@pytest.mark.parametrize("diet", FITS)
@pytest.mark.parametrize("allergens", [[], ["peanut"], ["dairy", "gluten"], ["tree_nut", "egg", "soy", "shellfish"]])
def test_every_dish_is_judged_correctly(diet, allergens):
    for dish in DISHES:
        safe = FITS[diet](dish) and not set(allergens) & set(dish["allergens"])
        assert (blocked_reason(dish, diet, allergens) is None) == safe, dish


@pytest.mark.parametrize(("typed", "expected"), [
    (["Peanuts"], ["peanut"]),
    (["tree nuts"], ["tree_nut"]),
    (["Tree-Nut"], ["tree_nut"]),
    (["nuts"], ["peanut", "tree_nut"]),
    (["milk", "Dairy", " "], ["dairy"]),
    (["Prawns", "eggs", "soya"], ["egg", "shellfish", "soy"]),
    (["Mustard"], ["mustard"]),
])
def test_allergen_names_are_normalised(typed, expected):
    assert normalize_allergens(typed) == expected


def test_unknown_allergen_is_matched_against_dish_names():
    fish = next(d for d in DISHES if d["name"] == "Fish Fry")
    assert allergen_conflicts(fish, normalize_allergens(["Fish"])) == ["fish"]
