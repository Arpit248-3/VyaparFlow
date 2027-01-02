from uuid import uuid4

import pytest

from backend.config import settings
from tests.backend.test_finance import advance, book, pay
from tests.backend.test_inventory import isolated_shop


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def test_ai_quality_guardian_catches_allergens_price_overrides_ambiguity_and_post_prep(shop):
    # 1. Ambiguous quantity + ambiguous datetime without hour + uncatalogued item
    ambig = (
        shop.post(
            "/api/messages",
            json={
                "customer": "Karan",
                "source": "Do ya teen mystery treats kal evening please, nut-free strictly",
            },
        )
        .raise_for_status()
        .json()
    )
    codes = {f["code"] for f in ambig["guardian_flags"]}
    assert "AMBIGUOUS_QUANTITY" in codes
    assert "UNSUPPORTED_ALLERGEN_GUARANTEE" in codes
    assert ambig["clarification_required"] is True

    # 2. Price mismatch against authoritative DB total (₹800 for 1 chocolate cake) + allergen warning
    draft = (
        shop.post("/api/messages", json={"customer": "Meera", "source": "1 kg cake for ₹200"})
        .raise_for_status()
        .json()
    )
    saved = (
        shop.patch(
            f"/api/proposals/{draft['id']}",
            json={
                "sku": "cake-1",
                "quantity": 1,
                "pickup": "2030-09-01T17:00",
                "notes": "Ensure vegan nut-free preparation",
                "version": draft["version"],
            },
        )
        .raise_for_status()
        .json()
    )
    saved_codes = {f["code"] for f in saved["guardian_flags"]}
    assert saved["total_paise"] == 80000
    assert "PRICE_AUTHORITATIVE_DB" in saved_codes
    assert "UNSUPPORTED_ALLERGEN_GUARANTEE" in saved_codes

    # 3. Approve order -> create a change proposal while confirmed -> start preparation -> Guardian & decision block edit cleanly
    order = (
        shop.post(
            f"/api/proposals/{saved['id']}/decision",
            json={"version": saved["version"], "action": "approve"},
        )
        .raise_for_status()
        .json()
    )
    followup = (
        shop.post(
            "/api/messages",
            json={
                "customer": "Meera",
                "source": "Change to 2 vanilla cakes",
                "thread_id": order["thread_id"],
            },
        )
        .raise_for_status()
        .json()
    )
    edited = (
        shop.patch(
            f"/api/proposals/{followup['id']}",
            json={
                "sku": "vanilla",
                "quantity": 2,
                "pickup": "2030-09-02T17:00",
                "notes": "",
                "target_id": order["id"],
                "version": followup["version"],
            },
        )
        .raise_for_status()
        .json()
    )
    advance(shop, order, "prepare")

    refreshed_drafts = shop.get("/api/bakery").raise_for_status().json()["drafts"]
    target_draft = next(d for d in refreshed_drafts if d["id"] == edited["id"])
    assert any(f["code"] == "POST_PREP_EDIT_BLOCKED" for f in target_draft["guardian_flags"])
    blocked = shop.post(
        f"/api/proposals/{edited['id']}/decision",
        json={"version": edited["version"], "action": "approve"},
    )
    assert blocked.status_code == 404
    assert "unavailable" in blocked.json()["detail"].lower()
    orders_now = shop.get("/api/bakery").raise_for_status().json()["orders"]
    unchanged = next(o for o in orders_now if o["id"] == order["id"])
    assert unchanged["status"] == "preparing"
    assert unchanged["items"][0]["sku"] == "cake-1"
    assert unchanged["quantity"] == 1


def test_full_business_lifecycle_modification_prep_cancel_refund_and_pickup(shop):
    # Track initial stock
    stock_before = {r["name"]: r for r in shop.get("/api/stock").json()}
    # 1. Book multi-item order (1 cake + 2 brownies)
    draft = (
        shop.post("/api/messages", json={"customer": "Aditi", "source": "Celebration order"})
        .raise_for_status()
        .json()
    )
    saved = (
        shop.patch(
            f"/api/proposals/{draft['id']}",
            json={
                "sku": "cake-1",
                "quantity": 1,
                "items": [{"sku": "cake-1", "quantity": 1}, {"sku": "brownie", "quantity": 2}],
                "pickup": "2030-09-10T17:00",
                "notes": "No nuts on box",
                "version": draft["version"],
            },
        )
        .raise_for_status()
        .json()
    )
    order = (
        shop.post(
            f"/api/proposals/{saved['id']}/decision",
            json={"version": saved["version"], "action": "approve"},
        )
        .raise_for_status()
        .json()
    )
    assert order["total_paise"] == 80000 + 16000

    # 2. Modify pickup time ONLY -> untouched item totals and notes preserved cleanly!
    mod = (
        shop.post(
            "/api/messages",
            json={
                "customer": "Aditi",
                "source": "Move pickup to 18:00 please",
                "thread_id": order["thread_id"],
            },
        )
        .raise_for_status()
        .json()
    )
    mod_saved = (
        shop.patch(
            f"/api/proposals/{mod['id']}",
            json={
                "sku": "cake-1",
                "quantity": 1,
                "items": [{"sku": "cake-1", "quantity": 1}, {"sku": "brownie", "quantity": 2}],
                "pickup": "2030-09-10T18:00",
                "notes": order["notes"],
                "target_id": order["id"],
                "version": mod["version"],
            },
        )
        .raise_for_status()
        .json()
    )
    order_v2 = (
        shop.post(
            f"/api/proposals/{mod_saved['id']}/decision",
            json={"version": mod_saved["version"], "action": "approve"},
        )
        .raise_for_status()
        .json()
    )
    assert order_v2["revision"] == 2
    assert order_v2["notes"] == "No nuts on box"
    assert order_v2["total_paise"] == 96000

    # 3. Record verified advance payment of ₹300, then test unstarted cancel vs post-prep cancel!
    order_v2 = pay(shop, order_v2, 30000, "adv-utr-300")
    # Unstarted cancel on another order releases all reservations.
    c_order = book(shop, "Vikram", "cupcake", 2, "2030-09-11T17:00").raise_for_status().json()
    c_after = advance(shop, c_order, "cancel")
    assert c_after["status"] == "cancelled"
    assert {r["name"]: r for r in shop.get("/api/stock").json()}["liners"]["reserved"] == 0

    # Start preparation on Aditi's order -> consumes stock -> then cancel -> does NOT restore consumed stock + records refund obligation!
    prepped = advance(shop, order_v2, "prepare")
    after_prep_stock = {r["name"]: r for r in shop.get("/api/stock").json()}
    consumed_cocoa = stock_before["cocoa"]["on_hand"] - after_prep_stock["cocoa"]["on_hand"]
    assert consumed_cocoa > 0

    # Post-prep cancellation must acknowledge_consumption and preserve consumed inventory.
    cancelled_post_prep = (
        shop.post(
            f"/api/orders/{prepped['id']}/stage",
            json={
                "revision": prepped["revision"],
                "action": "cancel",
                "acknowledge_consumption": True,
                "request_key": str(uuid4()),
            },
        )
        .raise_for_status()
        .json()
    )
    assert cancelled_post_prep["status"] == "cancelled"
    assert cancelled_post_prep["account"]["refund_due_paise"] == 30000
    after_cancel_stock = {r["name"]: r for r in shop.get("/api/stock").json()}
    assert after_cancel_stock["cocoa"]["on_hand"] == after_prep_stock["cocoa"]["on_hand"]


def test_demo_reset_confirmation_production_guard_and_pagination(shop, monkeypatch):
    # Requires exact confirmation phrase.
    bad = shop.post("/api/demo/reset", json={"confirm": "WRONG"})
    assert bad.status_code == 422

    # Blocked in production mode.
    monkeypatch.setattr(settings, "app_env", "production")
    assert shop.get("/api/bakery").raise_for_status().json()["can_reset"] is False
    prod_block = shop.post("/api/demo/reset", json={"confirm": "RESET_DEMO_WORKSPACE"})
    assert prod_block.status_code == 403
    monkeypatch.setattr(settings, "app_env", "test")

    # Reseeds cleanly with full 10 sample orders while preserving session.
    reset_resp = (
        shop.post("/api/demo/reset", json={"confirm": "RESET_DEMO_WORKSPACE", "sample_week": True})
        .raise_for_status()
        .json()
    )
    assert reset_resp["status"] == "reset"
    bakery = shop.get("/api/bakery").raise_for_status().json()
    assert bakery["can_reset"] is True
    assert len(bakery["orders"]) == 10

    # Verify paginated endpoints cleanly accept limit & offset.
    hist_page1 = shop.get("/api/history?limit=3&offset=0").raise_for_status().json()
    hist_page2 = shop.get("/api/history?limit=3&offset=3").raise_for_status().json()
    assert len(hist_page1) == 3
    assert hist_page1 != hist_page2
    crm_page1 = shop.get("/api/customers?limit=4&offset=0").raise_for_status().json()
    assert crm_page1["limit"] == 4
    assert len(crm_page1["items"]) == 4
    assert crm_page1["total"] >= 10
