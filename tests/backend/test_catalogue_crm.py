from uuid import uuid4

import pytest

from tests.backend.test_finance import advance, book
from tests.backend.test_inventory import isolated_shop


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def test_catalogue_summary_and_details_bom_and_history(shop):
    bakery = shop.get("/api/bakery").raise_for_status().json()
    summary = bakery["catalogue_summary"]
    assert summary["active_skus"] == 21
    assert summary["makeable_now"] > 0
    assert summary["average_price_paise"] > 0

    order = book(shop, "Ananya", "cupcake", 2, "2030-08-01T17:00").raise_for_status().json()
    advance(shop, order, "prepare")

    details = shop.get("/api/catalogue/cupcake/details").raise_for_status().json()
    assert details["sku"] == "cupcake"
    assert details["order_history"]["confirmed_orders_count"] == 1
    assert details["order_history"]["total_units_sold"] == 2
    assert details["order_history"]["revenue_paise"] == 16000
    assert "liners" in details["bottleneck_ingredients"]
    liners_bom = next(b for b in details["bom"] if b["ingredient"] == "liners")
    assert liners_bom["is_bottleneck"] is True
    assert liners_bom["consumed_total"] >= 2
    assert details["max_makeable_units"] == liners_bom["max_units_from_ingredient"]
    assert details["allergen_matrix"]["eggless_recipe"] is True
    assert details["allergen_matrix"]["owner_confirmation_required"]


def test_catalogue_patch_and_create_persist_dynamically(shop):
    updated = (
        shop.patch(
            "/api/catalogue/brownie",
            json={
                "price_paise": 9500,
                "lead_time_hours": 6,
                "prep_notes": "Warm gently before packing",
            },
        )
        .raise_for_status()
        .json()
    )
    assert updated["price_paise"] == 9500
    assert updated["lead_time_hours"] == 6
    assert updated["prep_notes"] == "Warm gently before packing"

    created = (
        shop.post(
            "/api/catalogue",
            json={
                "sku": "almond-cake",
                "name": "Almond Rose Cake",
                "price_paise": 98000,
                "category": "Cakes",
                "lead_time_hours": 24,
                "recipes": [{"ingredient": "flour", "amount": 250}],
            },
        )
        .raise_for_status()
        .json()
    )
    assert created["sku"] == "almond-cake"
    bakery = shop.get("/api/bakery").raise_for_status().json()
    assert bakery["catalogue_summary"]["active_skus"] == 22

    dup = shop.post(
        "/api/catalogue",
        json={"sku": "almond-cake", "name": "Dup", "price_paise": 5000},
    )
    assert dup.status_code == 409

    bad_ing = shop.post(
        "/api/catalogue",
        json={
            "sku": "mystery-tart",
            "name": "Mystery Tart",
            "price_paise": 5000,
            "recipes": [{"ingredient": "nonexistent_ing", "amount": 10}],
        },
    )
    assert bad_ing.status_code == 422


def test_customer_crm_crud_and_order_spend_rollup(shop):
    book(shop, "Priya", "cake-1", 1, "2030-08-05T17:00").raise_for_status()
    created = (
        shop.post(
            "/api/customers",
            json={
                "name": "Priya",
                "phone": "+91 98800 55443",
                "dietary_notes": "Eggless only",
                "allergen_notes": "Avoid peanut toppings",
            },
        )
        .raise_for_status()
        .json()
    )
    assert created["phone_normalized"] == "919880055443"

    edited = (
        shop.patch(
            f"/api/customers/{created['id']}",
            json={"dietary_notes": "100% eggless celebration boxes"},
        )
        .raise_for_status()
        .json()
    )
    assert edited["dietary_notes"] == "100% eggless celebration boxes"

    crm = shop.get("/api/customers").raise_for_status().json()
    priya = next(c for c in crm["items"] if c["name"] == "Priya")
    assert priya["orders_count"] == 1
    assert priya["lifetime_spend_paise"] == 80000
    assert priya["outstanding_paise"] == 80000
    assert priya["phone_normalized"] == "919880055443"
    _ = uuid4()
