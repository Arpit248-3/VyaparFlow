import json
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend import database, main, mock_payments
from backend.config import Settings, settings
from backend.models import Payment, PaymentWebhookEvent
from tests.backend.test_finance import advance, book
from tests.backend.test_inventory import isolated_shop


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def test_razorpay_live_key_rejected_hard(monkeypatch):
    live_prefix = "rzp_" + "live_"
    with pytest.raises(ValidationError):
        Settings(razorpay_key_id=live_prefix + "localblocked999")
    monkeypatch.setattr(settings, "razorpay_key_id", live_prefix + "monkeypatched")
    with pytest.raises(HTTPException):
        mock_payments._mode_and_secrets()


def test_mock_config_ignores_external_credentials_and_never_leaks_secrets(shop, monkeypatch):
    monkeypatch.setattr(settings, "razorpay_key_id", None)
    local_cfg = shop.get("/api/payments/mock/config").raise_for_status().json()
    assert local_cfg["mode"] == "LOCAL_SIMULATED_MOCK"
    assert local_cfg["key_id"] is None
    assert local_cfg["checkout_enabled"] is True
    assert local_cfg["webhook_secret_configured"] is False
    assert "vyaparflow-local-sim" not in json.dumps(local_cfg)

    import secrets

    from fastapi.testclient import TestClient

    for field in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"):
        monkeypatch.setenv(field, secrets.token_hex(32))
    assert Settings().razorpay_key_id is None
    test_cfg = shop.get("/api/payments/mock/config").raise_for_status().json()
    assert test_cfg == local_cfg
    assert test_cfg["mode"] == "LOCAL_SIMULATED_MOCK"
    assert test_cfg["key_id"] is None
    assert test_cfg["external_checkout"] is False
    assert test_cfg["webhook_secret_configured"] is False
    assert mock_payments.LOCAL_SIMULATOR_KEY_SECRET not in json.dumps(test_cfg)
    assert mock_payments.LOCAL_SIMULATOR_WEBHOOK_SECRET not in json.dumps(test_cfg)
    with TestClient(main.app) as anon:
        assert anon.get("/api/payments/razorpay/config").status_code == 404


def test_server_side_paise_calculation_and_overpayment_guard(shop, monkeypatch):
    order = book(shop, "Asha", "cake-1", 1, "2030-06-01T17:00").raise_for_status().json()
    assert order["total_paise"] == 80000

    # Negative/zero and overpayment are rejected cleanly.
    zero = shop.post(
        "/api/payments/mock/orders",
        json={"order_id": order["id"], "payment_scope": "advance", "custom_amount_inr": 0},
    )
    assert zero.status_code == 422
    over = shop.post(
        "/api/payments/mock/orders",
        json={"order_id": order["id"], "payment_scope": "advance", "custom_amount_inr": 900},
    )
    assert over.status_code == 409
    mismatch_full = shop.post(
        "/api/payments/mock/orders",
        json={"order_id": order["id"], "payment_scope": "full", "custom_amount_inr": 500},
    )
    assert mismatch_full.status_code == 409

    # Default advance rounds to exact integer paise server-side (50% of 80000).
    adv = (
        shop.post(
            "/api/payments/mock/orders",
            json={"order_id": order["id"], "payment_scope": "advance"},
        )
        .raise_for_status()
        .json()
    )
    assert adv["amount_paise"] == 40000
    assert adv["currency"] == "INR"
    assert adv["mode"] == "LOCAL_SIMULATED_MOCK"

    # Exact paise must persist without contacting a provider.
    import httpx
    monkeypatch.setattr(httpx, "request", lambda *a, **kw: pytest.fail("external request"))
    remote_ord = (
        shop.post(
            "/api/payments/mock/orders",
            json={
                "order_id": order["id"],
                "payment_scope": "advance",
                "custom_amount_inr": 199.99,
            },
        )
        .raise_for_status()
        .json()
    )
    assert remote_ord["mode"] == "LOCAL_SIMULATED_MOCK"
    assert remote_ord["amount_paise"] == 19999
    assert remote_ord["razorpay_order_id"].startswith("order_sim_")
    with Session(database.engine) as db:
        stored = db.get(Payment, remote_ord["payment_record_id"])
        assert stored.razorpay_order_id == remote_ord["razorpay_order_id"]
        assert stored.amount_paise == 19999
        assert stored.status == "reported"
        assert stored.provider == "LOCAL_SIMULATED_MOCK"

    # Cancelled order cannot create Razorpay orders.
    advance(shop, order, "cancel")
    cancelled_attempt = shop.post(
        "/api/payments/mock/orders",
        json={"order_id": order["id"], "payment_scope": "full"},
    )
    assert cancelled_attempt.status_code == 409


def test_checkout_hmac_verification_and_tampered_rejection(shop):
    order = book(shop, "Neha", "cake-1", 1, "2030-06-02T17:00").raise_for_status().json()
    created = (
        shop.post(
            "/api/payments/mock/orders",
            json={"order_id": order["id"], "payment_scope": "full"},
        )
        .raise_for_status()
        .json()
    )
    rzp_order_id = created["razorpay_order_id"]
    rzp_pay_id = "pay_sim_checkout_1"

    bad = shop.post(
        "/api/payments/mock/verify",
        json={
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_pay_id,
            "razorpay_signature": "0" * 64,
        },
    )
    assert bad.status_code == 400
    before = shop.get("/api/bakery").json()["orders"][0]
    assert before["account"]["verified_paise"] == 0
    assert before["account"]["outstanding_paise"] == 80000

    sig = mock_payments.sign_hmac_sha256(
        mock_payments.LOCAL_SIMULATOR_KEY_SECRET,
        f"{rzp_order_id}|{rzp_pay_id}".encode(),
    )
    ok = (
        shop.post(
            "/api/payments/mock/verify",
            json={
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_pay_id,
                "razorpay_signature": sig,
            },
        )
        .raise_for_status()
        .json()
    )
    assert ok["status"] == "captured"
    assert ok["order"]["account"]["verified_paise"] == 80000
    assert ok["order"]["account"]["outstanding_paise"] == 0

    # Manual verify/reject must reject Razorpay records cleanly.
    manual_claim = shop.post(
        f"/api/orders/{order['id']}/claims/{created['payment_record_id']}/decision",
        json={"action": "verify", "revision": ok["order"]["revision"], "request_key": str(uuid4())},
    )
    assert manual_claim.status_code == 409

    # Replay /verify is idempotent and creating another order on paid balance fails.
    replay = (
        shop.post(
            "/api/payments/mock/verify",
            json={
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_pay_id,
                "razorpay_signature": sig,
            },
        )
        .raise_for_status()
        .json()
    )
    assert replay["status"] == "already_verified"
    assert replay["order"]["account"]["verified_paise"] == 80000
    already_paid = shop.post(
        "/api/payments/mock/orders",
        json={"order_id": order["id"], "payment_scope": "full"},
    )
    assert already_paid.status_code == 409


def test_webhook_hmac_distinct_secret_dual_idempotency_and_forward_only(shop, monkeypatch):

    order = book(shop, "Kiran", "brownie", 2, "2030-06-03T16:00").raise_for_status().json()
    assert order["total_paise"] == 16000
    created = (
        shop.post(
            "/api/payments/mock/orders",
            json={"order_id": order["id"], "payment_scope": "full"},
        )
        .raise_for_status()
        .json()
    )
    rzp_order_id = created["razorpay_order_id"]

    # A checkout key must never authenticate events.
    unconfigured_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_no_fallback", "order_id": rzp_order_id}}},
        }
    ).encode("utf-8")
    no_fallback = shop.post(
        "/api/payments/mock/webhook",
        content=unconfigured_payload,
        headers={
            "x-mock-signature": mock_payments.sign_hmac_sha256(
                mock_payments.LOCAL_SIMULATOR_KEY_SECRET, unconfigured_payload
            ),
            "x-mock-event-id": "evt_fallback_reject",
        },
    )
    assert no_fallback.status_code == 401

    wh_secret = mock_payments.LOCAL_SIMULATOR_WEBHOOK_SECRET

    def send_webhook(event_name, event_id, payment_id, amount=16000, sig_override=None):
        raw = json.dumps(
            {
                "entity": "event",
                "event": event_name,
                "payload": {
                    "payment": {
                        "entity": {
                            "id": payment_id,
                            "order_id": rzp_order_id,
                            "amount": amount,
                            "currency": "INR",
                        }
                    }
                },
            }
        ).encode("utf-8")
        sig = sig_override or mock_payments.sign_hmac_sha256(wh_secret, raw)
        with TestClient(main.app) as anon:
            return anon.post(
                "/api/payments/mock/webhook",
                content=raw,
                headers={
                    "x-mock-signature": sig,
                    "x-mock-event-id": event_id,
                    "content-type": "application/json",
                },
            )

    # Tampered signature rejected with 401.
    tampered = send_webhook("payment.captured", "evt_bad", "pay_wh_1", sig_override="bad" * 21)
    assert tampered.status_code == 401

    # Pending/authorized webhook does NOT mark order paid!
    auth = send_webhook("payment.authorized", "evt_auth_1", "pay_wh_1").raise_for_status().json()
    assert auth["status"] == "authorized"
    mid = shop.get("/api/bakery").json()["orders"][0]
    assert mid["account"]["verified_paise"] == 0
    assert mid["account"]["outstanding_paise"] == 16000

    # Captured webhook marks paid.
    cap = send_webhook("payment.captured", "evt_cap_1", "pay_wh_1").raise_for_status().json()
    assert cap["status"] == "captured"
    paid = shop.get("/api/bakery").json()["orders"][0]
    assert paid["account"]["verified_paise"] == 16000
    assert paid["account"]["outstanding_paise"] == 0

    # Layer 1 idempotency: exact same x-mock-event-id ignored cleanly.
    dup1 = send_webhook("payment.captured", "evt_cap_1", "pay_wh_1").raise_for_status().json()
    assert dup1["status"] == "duplicate_ignored"

    # Layer 2 idempotency: overlapping order.paid with NEW event-id does not double-credit.
    dup2 = send_webhook("order.paid", "evt_order_paid_1", "pay_wh_1").raise_for_status().json()
    assert dup2["status"] == "already_settled_idempotent"

    # Forward-only rank: late out-of-order payment.failed cannot downgrade captured payment.
    late_fail = send_webhook("payment.failed", "evt_late_fail", "pay_wh_1").raise_for_status().json()
    assert late_fail["status"] == "already_settled_idempotent"
    final_ord = shop.get("/api/bakery").json()["orders"][0]
    assert final_ord["account"]["verified_paise"] == 16000
    assert final_ord["account"]["outstanding_paise"] == 0
    assert final_ord["account"]["claims"][0]["payment_status"] == "captured"

    # Payment.failed on a fresh order sets rejected/failed with 0 paid.
    ord2 = book(shop, "Rohan", "brownie", 1, "2030-06-03T18:00").raise_for_status().json()
    c2 = (
        shop.post(
            "/api/payments/mock/orders",
            json={"order_id": ord2["id"], "payment_scope": "full"},
        )
        .raise_for_status()
        .json()
    )
    fail_raw = json.dumps(
        {
            "event": "payment.failed",
            "payload": {
                "payment": {"entity": {"id": "pay_fail_only", "order_id": c2["razorpay_order_id"], "amount": 8000}}
            },
        }
    ).encode("utf-8")
    with TestClient(main.app) as anon:
        anon.post(
            "/api/payments/mock/webhook",
            content=fail_raw,
            headers={
                "x-mock-signature": mock_payments.sign_hmac_sha256(wh_secret, fail_raw),
                "x-mock-event-id": "evt_fail_ord2",
            },
        ).raise_for_status()
    ord2_after = next(o for o in shop.get("/api/bakery").json()["orders"] if o["id"] == ord2["id"])
    assert ord2_after["account"]["verified_paise"] == 0
    assert ord2_after["account"]["claims"][0]["status"] == "rejected"
    assert ord2_after["account"]["claims"][0]["payment_status"] == "failed"


def test_razorpay_payment_links_partial_and_full_refunds(shop, monkeypatch):

    wh_secret = mock_payments.LOCAL_SIMULATOR_WEBHOOK_SECRET
    order = book(shop, "Divya", "cake-1", 1, "2030-06-04T17:00").raise_for_status().json()
    link = (
        shop.post(
            "/api/payments/mock/payment-links",
            json={"order_id": order["id"], "payment_scope": "full"},
        )
        .raise_for_status()
        .json()
    )
    assert link["short_url"].startswith("http://127.0.0.1:5173/")

    # Partial payment via payment_link.partially_paid webhook (300 INR of 800 INR).
    partial_raw = json.dumps(
        {
            "event": "payment_link.partially_paid",
            "payload": {
                "payment": {"entity": {"id": "pay_plink_1", "amount": 30000}},
                "payment_link": {"entity": {"id": link["razorpay_payment_link_id"], "amount_paid": 30000}},
            },
        }
    ).encode("utf-8")
    with TestClient(main.app) as anon:
        anon.post(
            "/api/payments/mock/webhook",
            content=partial_raw,
            headers={
                "x-mock-signature": mock_payments.sign_hmac_sha256(wh_secret, partial_raw),
                "x-mock-event-id": "evt_plink_partial_1",
            },
        ).raise_for_status()

    mid = shop.get("/api/bakery").json()["orders"][0]
    assert mid["account"]["verified_paise"] == 30000
    assert mid["account"]["outstanding_paise"] == 50000

    # Issue partial refund (100 INR = 10000 paise).
    ref1 = (
        shop.post(
            "/api/payments/mock/refunds",
            json={"payment_id": link["payment_record_id"], "amount_paise": 10000, "reason": "Partial adjust"},
        )
        .raise_for_status()
        .json()
    )
    assert ref1["payment_status"] == "partially_refunded"
    assert ref1["order"]["account"]["refunded_paise"] == 10000

    # Cancel order -> remaining 200 INR becomes refund_due_paise.
    cancelled = advance(shop, ref1["order"], "cancel")
    assert cancelled["account"]["refund_due_paise"] == 20000

    # Attempting to over-refund (> remaining 20000 paise) is blocked.
    over_ref = shop.post(
        "/api/payments/mock/refunds",
        json={"payment_id": link["payment_record_id"], "amount_paise": 25000},
    )
    assert over_ref.status_code == 409

    # Refund remaining 20000 paise -> settled cleanly.
    ref2 = (
        shop.post(
            "/api/payments/mock/refunds",
            json={"payment_id": link["payment_record_id"], "amount_paise": 20000},
        )
        .raise_for_status()
        .json()
    )
    assert ref2["payment_status"] == "refunded"
    assert ref2["order"]["account"]["refunded_paise"] == 30000
    assert ref2["order"]["account"]["refund_due_paise"] == 0

    with Session(database.engine) as db:
        assert db.query(Payment).count() == 1
        assert db.query(PaymentWebhookEvent).count() == 1
