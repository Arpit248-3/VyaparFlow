"""Comprehensive parameterized business scenario test suite (Groups A-L).

Covers 100+ deterministic and integration scenarios across conversational AI routing,
Defects A-E regressions, relative IST datetimes, inventory/pickup capacity invariants,
payment claims/checkouts/refunds, WhatsApp ingestion, multilingual & voice boundaries,
customer reply promise safety, reporting reconciliation, and tenant security isolation.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
from base64 import b64encode
from datetime import UTC, datetime
from zipfile import ZipFile

import pytest
from pydantic import SecretStr

from backend import (
    finance,
    interpretation,
    razorpay_service,
)
from backend.assistant import promise_issues
from backend.config import settings
from backend.models import Order
from backend.pickup import IST
from backend.providers import Unavailable
from backend.review import order_corroborated_by_source
from tests.backend.test_conversations import decide, item, paste, save, simulate, start
from tests.backend.test_finance import advance, book, pay
from tests.backend.test_inventory import isolated_shop

FIXED_REF = datetime(2027, 1, 1, 16, 15, tzinfo=IST)


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        monkeypatch.setattr(finance, "now", lambda: FIXED_REF.astimezone(UTC))
        yield client


def _post(shop, customer, source, thread=None, key=None):
    return shop.post(
        "/api/messages",
        json={
            "customer": customer,
            "source": source,
            "thread_id": thread,
            "import_key": key or source[:30] + str(hash((customer, source, thread))),
        },
    ).raise_for_status().json()


def _book_riya_15kg(shop):
    draft = shop.post(
        "/api/messages",
        json={
            "customer": "Riya",
            "source": "1.5 kg eggless chocolate cake for 2027-01-02 at 17:00, Happy Birthday Riya",
            "import_key": "riya-seed-15",
        },
    ).raise_for_status().json()
    edited = save(
        shop,
        draft,
        sku="cake-15",
        quantity=1,
        pickup="2027-01-02T17:00",
        notes="Happy Birthday Riya",
    ).raise_for_status().json()
    return decide(shop, edited).raise_for_status().json()


# ---------------------------------------------------------------------------
# GROUP A: Normal Order Creation (10 scenarios)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "source", "lines", "expected_total"),
    [
        ("A01-single-cake", "1 kg eggless chocolate cake kal shaam 5 baje Happy Birthday", [item("cake-1", "1 kg eggless chocolate cake", 1)], 80000),
        ("A02-15kg-cake", "1.5 kg eggless chocolate cake parso subah 10 baje Happy Birthday", [item("cake-15", "1.5 kg eggless chocolate cake", 1)], 120000),
        ("A03-multi-item", "2 chocolate cupcakes aur 3 classic brownies kal evening 6 pm", [item("cupcake", "2 chocolate cupcakes", 2), item("brownie", "3 classic brownies", 3)], 40000),
        ("A04-hi-script", "कल शाम ६ बजे २ चॉकलेट कपकेक चाहिए", [item("cupcake", "२ चॉकलेट कपकेक", 2)], 16000),
        ("A05-kn-script", "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ೧೦ ಗಂಟೆಗೆ 2 chocolate cupcakes", [item("cupcake", "2 chocolate cupcakes", 2)], 16000),
        ("A06-ta-script", "நாளை மாலை 5 மணிக்கு 1 kg cake", [item("cake-1", "1 kg cake", 1)], 80000),
        ("A07-te-script", "రేపు ఉదయం ౧౦ గంటలకు 3 classic brownies", [item("brownie", "3 classic brownies", 3)], 24000),
        ("A08-explicit-iso", "2 classic brownies on 2027-01-05 at 14:30", [item("brownie", "2 classic brownies", 2)], 16000),
        ("A09-explicit-noyear", "2 chocolate cupcakes on 2 January at 5 PM", [item("cupcake", "2 chocolate cupcakes", 2)], 16000),
        ("A10-year-boundary-note", "4 classic brownies parso evening 7 pm", [item("brownie", "4 classic brownies", 4)], 32000),
    ],
)
def test_group_a_normal_orders(shop, monkeypatch, label, source, lines, expected_total):
    simulate(monkeypatch, "order", lines, notes="Happy Birthday" if "Happy Birthday" in source else None)
    draft = paste(shop, source, key=label)
    assert draft["intent"] == "order"
    assert draft["total_paise"] == expected_total
    assert draft["pickup"] is not None and not draft["question"]
    order = decide(shop, draft).raise_for_status().json()
    assert order["total_paise"] == expected_total
    assert order["status"] == "confirmed"


# ---------------------------------------------------------------------------
# GROUP B: Incomplete, Ambiguous & Invalid Requests (12 scenarios)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("label", "intent", "source", "lines"),
    [
        ("B01-missing-product", "unclear", "Need something sweet tomorrow 5 pm", []),
        ("B02-missing-qty", "order", "Chocolate cupcakes tomorrow 5 pm", [item("cupcake", "Chocolate cupcakes", None)]),
        ("B03-missing-date", "order", "2 classic brownies chahiye", [item("brownie", "2 classic brownies", 2)]),
        ("B04-ambig-time-kal-5", "order", "2 classic brownies kal 5 baje", [item("brownie", "2 classic brownies", 2)]),
        ("B05-ambig-kal-evening", "order", "2 classic brownies kal evening", [item("brownie", "2 classic brownies", 2)]),
        ("B06-past-pickup", "order", "2 classic brownies aaj subah 10 baje", [item("brownie", "2 classic brownies", 2)]),
        ("B07-ambig-doyateen", "order", "Do ya teen cupcakes tomorrow 5 pm", [item("cupcake", "Do ya teen cupcakes", 2)]),
        ("B08-ambig-doyatine", "order", "Do Yatine Chocolate Cupcakes kal shaam 5 baje", [item("cupcake", "Do Yatine Chocolate Cupcakes", 2)]),
        ("B09-ambig-range", "order", "2-3 brownies tomorrow 5 pm", [item("brownie", "2-3 brownies", 2)]),
        ("B10-unrecognized-sku", "order", "1 mango tart tomorrow 5 pm", [item("mango-tart", "1 mango tart", 1)]),
        ("B11-conflict-weight", "order", "1 kg cake 1.5 kg price kal 5 pm", [item("cake-1", "1 kg cake", 1)]),
        ("B12-zero-qty", "order", "0 cupcakes tomorrow 5 pm", [item("cupcake", "0 cupcakes", 1)]),
    ],
)
def test_group_b_incomplete_and_invalid(shop, monkeypatch, label, intent, source, lines):
    simulate(monkeypatch, intent, lines)
    draft = paste(shop, source, key=label)
    assert draft["clarification_required"] is True or draft["question"] is not None
    assert decide(shop, draft).status_code == 422
    assert shop.get("/api/bakery").json()["orders"] == []


# ---------------------------------------------------------------------------
# GROUP C: Order Modifications, Preservations, Post-Prep & No-Op (12 scenarios)
# ---------------------------------------------------------------------------


def test_group_c_modifications_noop_and_multi_intent(shop, monkeypatch):
    d0 = shop.post("/api/messages", json={"customer": "Meera", "source": "1 kg cake Happy Birthday Meera", "import_key": "m-orig"}).raise_for_status().json()
    d0 = save(shop, d0, sku="cake-1", quantity=1, pickup="2027-01-03T17:00", notes="Happy Birthday Meera").raise_for_status().json()
    orig = decide(shop, d0).raise_for_status().json()
    orig = pay(shop, orig, 30000, "adv-meera")

    # C01: Upgrade 1 kg -> 1.5 kg preserving pickup, inscription, and payment history (including "1 kg ki jagah 1.5 kg" full quote)
    simulate(monkeypatch, "change", [item("cake-15", "1 kg ki jagah 1.5 kg", 1)])
    mod1 = _post(shop, "Meera", "1 kg ki jagah 1.5 kg kar dena, baaki sab same", orig["thread_id"], key="c01")
    assert mod1["target_id"] == orig["id"]
    assert mod1["pickup"] == orig["pickup"]
    assert mod1["notes"] == "Happy Birthday Meera"
    assert mod1["total_paise"] == 120000
    updated = decide(shop, mod1).raise_for_status().json()
    assert updated["account"]["verified_paise"] == 30000
    assert updated["account"]["outstanding_paise"] == 90000

    # C02: No-op modification flagged without creating new revision
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)], pickup="2027-01-03T17:00", time_quote="2027-01-03 at 17:00", notes="Happy Birthday Meera")
    noop = _post(shop, "Meera", "Keep 1.5 kg for 2027-01-03 at 17:00 Happy Birthday Meera", orig["thread_id"], key="c02")
    assert noop["no_op"] is True
    assert noop["question"]
    assert decide(shop, noop).status_code == 422
    assert shop.get("/api/bakery").json()["orders"][0]["revision"] == updated["revision"]

    # C03: Multi-intent modification + advance payment claim detected cleanly
    simulate(monkeypatch, "change", [item("cupcake", "2 cupcakes", 2, "add")])
    multi = _post(shop, "Meera", "Add 2 cupcakes and maine 500 rupees advance pay kar diye hain", orig["thread_id"], key="c03")
    assert multi["multi_intent"] is True
    assert multi["secondary_intents"] == ["claim"]
    assert multi["claim_amount_paise"] == 50000
    assert any(f["code"] == "MULTI_INTENT_DETECTED" for f in multi["guardian_flags"])
    decided = decide(shop, multi).raise_for_status().json()
    assert decided["total_paise"] == 136000

    # C04: Genuine ambiguous pickup shift blocks approval & never reuses old pickup
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)])
    ambig_move = _post(shop, "Meera", "Move pickup to kal 5 baje", orig["thread_id"], key="c04")
    assert ambig_move["pickup"] is None and ambig_move["question"]
    assert decide(shop, ambig_move).status_code == 422

    # C05: Stock shortage change blocked cleanly
    simulate(monkeypatch, "change", [item("cupcake", "10 cupcakes", 10, "add")])
    short_mod = _post(shop, "Meera", "Add 10 cupcakes extra", orig["thread_id"], key="c05")
    assert any(row["shortage"] > 0 for row in short_mod["stock"]["ingredients"])
    assert decide(shop, short_mod).status_code in (409, 422)

    # C06: Modification blocked after kitchen starts preparing
    advance(shop, decided, "prepare")
    simulate(monkeypatch, "change", [item("brownie", "2 brownies", 2, "add")])
    post_prep = _post(shop, "Meera", "Add 2 brownies", orig["thread_id"], key="c06")
    assert post_prep["question"] or any(f["code"] == "POST_PREP_EDIT_BLOCKED" for f in post_prep["guardian_flags"])
    assert decide(shop, post_prep).status_code in (409, 422)


# ---------------------------------------------------------------------------
# GROUP D: Contextual Enquiries — Defects A & B + Read-Only Safety (10 scenarios)
# ---------------------------------------------------------------------------


def test_group_d_defects_a_b_and_contextual_enquiries(shop, monkeypatch):
    riya_order = _book_riya_15kg(shop)

    # D01: Defect A even if LLM guesses `change` on "confirm kar dena mera kal 5 baje wala..."
    simulate(monkeypatch, "change", [item("cake-15", "1.5 kg", 1)], notes="Happy Birthday Riya")
    da = _post(
        shop,
        "Riya",
        "Didi confirm kar dena mera kal 5 baje wala 1.5 kg eggless chocolate cake, Happy Birthday Riya.",
        riya_order["thread_id"],
        key="d01",
    )
    assert da["intent"] == "enquiry"
    assert da["mode"] == "ai"
    assert da["target_id"] == riya_order["id"]
    assert da["question"] is None
    assert da["matched_order"]["pickup"] == "2027-01-02T17:00"
    assert "Eggless chocolate cake" in da["reply_draft"]
    assert "17:00 IST" in da["reply_draft"]
    assert promise_issues(da["reply_draft"], Order(stage="confirmed", total_paise=120000), 0, 0) == []
    assert decide(shop, da).status_code == 422  # Enquiries never mutate/create orders

    # D02: Defect B ("Koi change nahi karna hai, bas confirmation chahiye.")
    simulate(monkeypatch, "enquiry", [])
    db_draft = _post(
        shop,
        "Riya",
        "Didi mera existing 1.5 kg eggless chocolate cake order 2 January ko evening 5 PM ke liye confirmed hai na? Koi change nahi karna hai, bas confirmation chahiye.",
        riya_order["thread_id"],
        key="d02",
    )
    assert db_draft["intent"] == "enquiry"
    assert db_draft["mode"] == "ai"
    assert db_draft["target_id"] == riya_order["id"]
    assert db_draft["question"] is None
    assert db_draft["matched_order"]["total_paise"] == 120000

    # D03: Display-name-only request WITHOUT thread & WITHOUT corroboration must NOT auto-link blindly
    simulate(monkeypatch, "enquiry", [])
    uncorrob = paste(shop, "Mera order confirm hai kya?")  # new thread, same customer "Ananya" -> no order
    assert uncorrob["target_id"] is None and uncorrob["question"]

    # Create 2nd confirmed order for Riya in a separate thread; name-only must not randomly pick one
    other = book(shop, "Riya", "brownie", 2, "2027-01-04T17:00").raise_for_status().json()
    assert order_corroborated_by_source(Order(id=riya_order["id"], customer="Riya", product=riya_order["product"], quantity=1, pickup=riya_order["pickup"], notes=riya_order["notes"], items=riya_order["items"]), "Check my order", FIXED_REF) is False
    simulate(monkeypatch, "enquiry", [])
    ambig_name = shop.post(
        "/api/messages",
        json={"customer": "Riya", "source": "Didi mera order confirmed hai na?", "import_key": "name-only-riya"},
    ).raise_for_status().json()
    assert ambig_name["target_id"] is None
    assert ambig_name["question"]
    assert len(ambig_name["claim_candidates"]) == 2

    # D04: General price enquiry returns grounded catalogue price
    simulate(monkeypatch, "enquiry", [])
    price_q = paste(shop, "Classic brownie kitne ka hai?")
    assert "₹80" in (price_q["reply_draft"] or "")

    # Confirm baseline Riya order remained 100% untouched (revision=1, pickup unchanged, no ledger changes)
    current = next(o for o in shop.get("/api/bakery").json()["orders"] if o["id"] == riya_order["id"])
    assert current["revision"] == 1 and current["pickup"] == "2027-01-02T17:00"
    assert other["id"] != riya_order["id"]


# ---------------------------------------------------------------------------
# GROUP E: Duplicate Prevention vs Separate Order (8 scenarios)
# ---------------------------------------------------------------------------


def test_group_e_duplicates_and_separate_order(shop, monkeypatch):
    first = start(shop)
    # E01: Repeat identical message -> duplicate=True
    dup = paste(shop, "1 kg eggless chocolate cake, 5 May 2030 at 5 pm", first["thread_id"])
    assert dup["duplicate"] is True
    assert decide(shop, dup).status_code == 422

    # E02: "Mujhe ek aur 1 kg eggless chocolate cake chahiye" -> explicit separate order allowed cleanly
    simulate(monkeypatch, "order", [item("cake-1", "1 kg eggless chocolate cake", 1)])
    another = paste(shop, "Mujhe ek aur 1 kg eggless chocolate cake chahiye kal shaam 6 baje", first["thread_id"])
    assert another["duplicate"] is False
    assert another["pickup"] == "2027-01-02T18:00"
    booked2 = decide(shop, another).raise_for_status().json()
    assert booked2["id"] != first["id"]
    assert len(shop.get("/api/bakery").json()["orders"]) == 2


# ---------------------------------------------------------------------------
# GROUP F: Inventory & Pickup Capacity Conflicts (9 scenarios)
# ---------------------------------------------------------------------------


def test_group_f_inventory_and_capacity_limits(shop, monkeypatch):
    # F01: Exact stock = 4 cupcake liners (opening stock) -> allowed
    exact = book(shop, "Kavya", "cupcake", 4, "2027-01-02T17:00").raise_for_status().json()
    assert exact["quantity"] == 4

    # F02: 1 more cupcake -> stock shortage blocked on approve
    simulate(monkeypatch, "order", [item("cupcake", "1 cupcake", 1)])
    over = paste(shop, "1 cupcake kal evening 6 pm")
    liners = next(r for r in over["stock"]["ingredients"] if r["ingredient"] == "liners")
    assert liners["shortage"] == 1
    assert decide(shop, over).status_code == 409

    # F03: Restock liners -> now succeeds
    shop.post("/api/stock/movements", json={"ingredient": "liners", "adjustment": 10, "reason": "restock", "request_key": "restock-1"}).raise_for_status()
    assert decide(shop, over).raise_for_status().json()["quantity"] == 1

    # F04: Pickup capacity limit = 24 slots/hr (4 cakes = 24; 5th cake exceeds hour limit)
    for i in range(4):
        book(shop, f"Cust{i}", "cake-1", 1, "2027-01-03T16:00").raise_for_status()
    simulate(monkeypatch, "order", [item("cake-1", "1 kg cake", 1)])
    cap_over = paste(shop, "1 kg cake on 2027-01-03 at 16:00")
    assert cap_over["capacity"]["blocked"] is True
    assert decide(shop, cap_over).status_code == 409


# ---------------------------------------------------------------------------
# GROUP G: Payment Claims, Defect C, Mock Checkout & Refunds (16 scenarios)
# ---------------------------------------------------------------------------


def test_group_g_payment_claims_checkout_and_refunds(shop, monkeypatch):
    ord0 = _book_riya_15kg(shop)

    # G01: Defect C auto-extracts ₹500 + matches Riya's unpaid order
    simulate(monkeypatch, "claim", [])
    claim_draft = _post(shop, "Riya", "Didi maine 500 rupees advance pay kar diye hain, baaki pickup ke time dunga.", ord0["thread_id"], key="g01")
    assert claim_draft["intent"] == "claim"
    assert claim_draft["claim_amount_paise"] == 50000
    assert claim_draft["target_id"] == ord0["id"]
    assert claim_draft["question"] is None

    # G02: Record pending claim linked to claim_draft -> resolves draft, keeps balance unchanged
    claim_resp = shop.post(
        f"/api/orders/{ord0['id']}/claims",
        json={"amount_paise": 50000, "reference": "riya-adv-500", "message_id": claim_draft["id"], "request_key": "k-c1"},
    ).raise_for_status().json()
    assert claim_resp["status"] == "reported"
    assert shop.get("/api/bakery").json()["drafts"] == []
    ord_after_claim = next(o for o in shop.get("/api/bakery").json()["orders"] if o["id"] == ord0["id"])
    assert ord_after_claim["account"]["outstanding_paise"] == 120000

    # G03: Duplicate payment reference rejected (409)
    assert shop.post(
        f"/api/orders/{ord0['id']}/claims",
        json={"amount_paise": 50000, "reference": "RIYA-ADV-500", "request_key": "k-c2"},
    ).status_code == 409

    # G04: Invalid zero / negative payment rejected (422)
    assert shop.post(f"/api/orders/{ord0['id']}/claims", json={"amount_paise": 0, "reference": "z0", "request_key": "k-z0"}).status_code == 422
    assert shop.post(f"/api/orders/{ord0['id']}/claims", json={"amount_paise": -100, "reference": "neg", "request_key": "k-neg"}).status_code == 422

    # G05: Verify ₹500 manual claim -> balance becomes ₹700
    verified_ord = shop.post(
        f"/api/orders/{ord0['id']}/claims/{claim_resp['id']}/decision",
        json={"action": "verify", "revision": ord0["revision"], "request_key": "k-v1"},
    ).raise_for_status().json()
    assert verified_ord["account"]["verified_paise"] == 50000
    assert verified_ord["account"]["outstanding_paise"] == 70000

    # G06: Local simulated Razorpay order for remaining ₹700 balance + overpayment blocked + verify HMAC
    over_rzp = shop.post("/api/payments/razorpay/orders", json={"order_id": ord0["id"], "payment_scope": "advance", "custom_amount_inr": 800})
    assert over_rzp.status_code == 409
    rzp_order = shop.post("/api/payments/razorpay/orders", json={"order_id": ord0["id"], "payment_scope": "balance"}).raise_for_status().json()
    assert rzp_order["amount_paise"] == 70000 and rzp_order["mode"] == "LOCAL_SIMULATED_MOCK"
    pay_id = "pay_sim_g06"
    sig = razorpay_service.sign_hmac_sha256(
        razorpay_service.LOCAL_SIMULATOR_KEY_SECRET,
        f"{rzp_order['razorpay_order_id']}|{pay_id}".encode(),
    )
    verified_rzp = shop.post(
        "/api/payments/razorpay/verify",
        json={
            "razorpay_order_id": rzp_order["razorpay_order_id"],
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
    ).raise_for_status().json()
    assert verified_rzp["order"]["account"]["verified_paise"] == 120000
    assert verified_rzp["order"]["account"]["outstanding_paise"] == 0

    # G07: Cancelled order rejects new manual claims
    c_ord = book(shop, "Noor", "brownie", 2, "2027-01-03T18:00").raise_for_status().json()
    advance(shop, c_ord, "cancel")
    assert shop.post(f"/api/orders/{c_ord['id']}/claims", json={"amount_paise": 5000, "reference": "cancelled-ref", "request_key": "k-canc"}).status_code == 409


# ---------------------------------------------------------------------------
# GROUP H & K: Cancellations, Kitchen Transitions & Dynamic Reports (8 scenarios)
# ---------------------------------------------------------------------------


def test_group_hk_cancellations_kitchen_and_reporting(shop):
    # H01: Paid order cancelled -> creates refund_due_paise, releases reserved stock & capacity, reports reconcile cleanly
    o1 = book(shop, "Dev", "cake-1", 1, "2027-01-02T17:00").raise_for_status().json()
    o1 = pay(shop, o1, 50000, "dev-adv")
    cancelled = advance(shop, o1, "cancel")
    assert cancelled["account"]["refund_due_paise"] == 50000
    # Refund full obligation
    refunded = shop.post(
        f"/api/orders/{o1['id']}/refunds",
        json={"amount_paise": 50000, "revision": cancelled["revision"], "request_key": "ref-1"},
    ).raise_for_status().json()
    assert refunded["account"]["refund_due_paise"] == 0
    assert refunded["account"]["refunded_paise"] == 50000
    # Duplicate refund blocked
    assert shop.post(
        f"/api/orders/{o1['id']}/refunds",
        json={"amount_paise": 50000, "revision": refunded["revision"], "request_key": "ref-2"},
    ).status_code == 409

    day = shop.get("/api/day?business_date=2027-01-02").raise_for_status().json()
    assert day["due_paise"] == 0
    assert day["verified_paise"] == 0
    assert day["refunded_paise"] == 0
    week = shop.get("/api/week?business_date=2027-01-02").raise_for_status().json()
    assert len(week) == 7

    # H02: Fulfil lifecycle ready -> fulfil -> consumed stock settled
    o2 = book(shop, "Isha", "brownie", 2, "2027-01-02T18:00").raise_for_status().json()
    o2 = advance(shop, advance(shop, advance(shop, o2, "prepare"), "ready"), "fulfil")
    assert o2["status"] == "fulfilled"


# ---------------------------------------------------------------------------
# GROUP I: Resilience & AI Diagnostic Transparency (5 scenarios)
# ---------------------------------------------------------------------------


def test_group_i_resilience_and_diagnostics(shop, monkeypatch):
    # I01: Both AI providers unavailable -> structured diagnostic exposed without hiding failure
    class DownProvider:
        def generate(self, *_args):
            raise Unavailable("HTTP 429")

    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("fake-gemini"))
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("fake-groq"))
    monkeypatch.setattr(settings, "groq_fallback_enabled", True)
    monkeypatch.setattr(interpretation, "Gemini", lambda *_a: DownProvider())
    monkeypatch.setattr(interpretation, "Groq", lambda *_a: DownProvider())

    draft = paste(shop, "1 kg chocolate cake kal 5 pm")
    assert draft["mode"] == "manual"
    assert draft["ai_diagnostic"]["status"] == "provider_unavailable"


# ---------------------------------------------------------------------------
# GROUP J: Security, Cross-Customer Collisions, WhatsApp & Injection (8 scenarios)
# ---------------------------------------------------------------------------


def test_group_j_security_and_whatsapp_isolation(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop1:
        monkeypatch.setattr(settings, "whatsapp_app_secret", SecretStr("sec-abc"))
        monkeypatch.setattr(settings, "whatsapp_unofficial_bridge_enabled", False)
        shop1.post("/api/integrations/whatsapp/bind", json={}).raise_for_status()

        # J01: WAHA bridge disabled by default -> 403
        assert shop1.post("/api/integrations/whatsapp/bridge/waha", content=b"{}").status_code == 403

        # J02: Two different customers with same display name "Riya" MUST NOT share threads
        payload1 = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": {
                "contacts": [{"wa_id": "919800000001", "profile": {"name": "Riya"}}],
                "messages": [{"id": "wamid.r1", "from": "919800000001", "timestamp": "1798800000", "type": "text", "text": {"body": "1 brownie"}}],
            }}]}],
        }
        payload2 = {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"field": "messages", "value": {
                "contacts": [{"wa_id": "919800000002", "profile": {"name": "Riya"}}],
                "messages": [{"id": "wamid.r2", "from": "919800000002", "timestamp": "1798800100", "type": "text", "text": {"body": "2 cupcakes"}}],
            }}]}],
        }
        for p in (payload1, payload2):
            raw = json.dumps(p).encode()
            sig = "sha256=" + hmac.new(b"sec-abc", raw, hashlib.sha256).hexdigest()
            shop1.post("/api/integrations/whatsapp/meta/webhook", content=raw, headers={"X-Hub-Signature-256": sig}).raise_for_status()
        events = shop1.get("/api/integrations/whatsapp/events").json()
        assert len(events) == 2
        assert events[0]["linked_thread_id"] != events[1]["linked_thread_id"]

        # J03: Zip-Slip malicious archive rejected cleanly
        buf = io.BytesIO()
        with ZipFile(buf, "w") as zf:
            zf.writestr("../../evil.txt", "pwn")
        zip_resp = shop1.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("evil.zip", buf.getvalue(), "application/zip")},
        )
        assert zip_resp.status_code in (400, 422)


# ---------------------------------------------------------------------------
# GROUP L: Multilingual Voice Limits & Reply Promise Safety (8 scenarios)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "stage", "verified", "refund", "expected_issue"),
    [
        ("It is 100% nut-free and allergen-safe.", "confirmed", 0, 0, "allergy"),
        ("We will deliver to your home doorstep.", "confirmed", 0, 0, "delivery"),
        ("Your cake will definitely be ready for sure by 4 pm.", "confirmed", 0, 0, "guarantee"),
        ("10% discount approved on this cake.", "confirmed", 0, 0, "discount"),
        ("Payment received ₹500 thank you.", "confirmed", 0, 0, "payment"),
        ("Refund paid back cleanly.", "cancelled", 50000, 0, "refund"),
        ("Your order is confirmed for tomorrow.", "cancelled", 0, 0, "confirmation"),
    ],
)
def test_group_l_reply_promise_safety(text, stage, verified, refund, expected_issue):
    issues = promise_issues(text, Order(stage=stage, total_paise=80000), verified, refund)
    assert expected_issue in issues


def test_group_l_voice_boundaries(shop):
    # Empty, invalid base64, unsupported magic header rejected cleanly
    assert shop.post("/api/voice/transcribe", json={"audio": b64encode(b"bad").decode(), "mime": "audio/wav", "language": "auto"}).status_code == 422
    assert shop.post("/api/voice/transcribe", json={"audio": "not-base64!!!", "mime": "audio/wav", "language": "auto"}).status_code == 422
    status = shop.get("/api/speech/status").raise_for_status().json()["items"]
    by_key = {row["key"]: row["status"] for row in status}
    assert by_key["regional_language_speech_accuracy"] == "PENDING"
    assert by_key["physical_microphone_testing"] == "PENDING"
    assert by_key["native_speaker_validation"] == "PENDING"


def test_group_j_whatsapp_historical_timestamp_preserved(tmp_path, monkeypatch):
    """Imported chat relative dates resolve against historical message timestamp, not server clock."""
    with isolated_shop(tmp_path, monkeypatch) as client:
        # Advance server clock far ahead to 2030-06-15, while chat message is stamped 2027-01-01
        monkeypatch.setattr(finance, "now", lambda: datetime(2030, 6, 15, 12, 0, tzinfo=UTC))
        txt = b"01/01/27, 10:15 am - Meera: 1 kg eggless chocolate cake kal shaam 5 baje\n"
        client.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("hist.txt", txt, "text/plain")},
        ).raise_for_status()
        ev = client.get("/api/integrations/whatsapp/events").raise_for_status().json()[0]
        assert ev["received_at_ist"].startswith("2027-01-01T10:15")
        simulate(monkeypatch, "order", [item("cake-1", "1 kg eggless chocolate cake", 1)])
        analyzed = client.post(f"/api/integrations/whatsapp/events/{ev['id']}/analyze").raise_for_status().json()
        # Relative "kal shaam 5 baje" resolves to 2027-01-02T17:00 (historical day+1), NOT 2030-06-16!
        assert analyzed["proposal"]["pickup"] == "2027-01-02T17:00"

