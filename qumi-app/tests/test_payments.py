import hmac
import json
from concurrent.futures import ThreadPoolExecutor

from helpers import START, basket, place, stage, state
from sqlalchemy import func, select

from qumi.db import PaymentEvent, transaction


def book(desk):
    return place(desk, basket(day=0)).raise_for_status().json()["order"]["id"]


def test_manual_payments_and_refund_limits(desk):
    order = book(desk)
    path = f"/api/orders/{order}/payments"
    data = {
        "amount_paise": 85000,
        "request_key": "payment-one",
        "provider_txn_ref": "txn",
    }
    assert desk.post("/api/orders/999/payments", json=data).status_code == 404
    for value in [0, True, "100", 1.5]:
        assert desk.post(path, json={**data, "amount_paise": value}).status_code == 422
    first = desk.post(path, json=data).raise_for_status().json()
    assert first["payment"]["status"] == "captured"
    replay = desk.post(path, json=data).raise_for_status().json()
    assert replay["replayed"] and replay["id"] == first["id"]
    assert desk.post(path, json={**data, "request_key": "another"}).json()["replayed"]
    for change in [
        {"provider_txn_ref": "other"},
        {"amount_paise": 42},
        {"provider": "other"},
    ]:
        assert desk.post(path, json={**data, **change}).status_code == 409
    second_order = place(desk, basket(day=1)).raise_for_status().json()["order"]
    second_path = f"/api/orders/{second_order['id']}/payments"
    conflict = desk.post(second_path, json={**data, "request_key": "payment-two"})
    assert conflict.status_code == 409
    overpayment = desk.post(path, json={"amount_paise": 1, "request_key": "extra"})
    assert overpayment.status_code == 409
    assert "exceeds the order total" in overpayment.json()["detail"]

    second_payment = (
        desk.post(
            second_path, json={"amount_paise": 85000, "request_key": "payment-two"}
        )
        .raise_for_status()
        .json()
    )
    refunds = f"/api/payments/{first['id']}/refunds"
    refund = {
        "request_key": "refund-one",
        "reason": "Changed size",
        "amount_paise": 50000,
        "provider_refund_ref": "r1",
    }
    assert desk.post(refunds, json=refund).is_success
    assert desk.post(refunds, json={**refund, "request_key": "retry"}).json()[
        "replayed"
    ]
    assert desk.post(refunds, json={**refund, "reason": "different"}).status_code == 409
    conflict = desk.post(
        f"/api/payments/{second_payment['id']}/refunds",
        json={**refund, "request_key": "refund-two"},
    )
    assert conflict.status_code == 409
    assert "Refund request changed" in conflict.json()["detail"]
    assert (
        desk.post(
            refunds, json={**refund, "request_key": "r2", "provider_refund_ref": "r2"}
        ).status_code
        == 409
    )
    view = stage(desk, order, "prepare").raise_for_status().json()
    assert view["paid_paise"] == 85000 and view["refunded_paise"] == 50000
    assert view["balance_due_paise"] == 50000
    assert desk.post(refunds, json=refund).json()["replayed"]
    blocked = desk.post(
        refunds, json={"amount_paise": 1, "reason": "Late", "request_key": "new"}
    )
    assert (
        blocked.status_code == 409
        and blocked.json()["detail"] == "Preparation already started."
    )


def test_concurrent_payment_and_refund(desk):
    path = f"/api/orders/{book(desk)}/payments"

    def pay(key):
        return desk.post(
            path, json={"amount_paise": 60000, "request_key": key, "provider": "upi"}
        )

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(pay, ["a", "b"] * 2))
    assert sorted(r.status_code for r in results) == [200, 200, 409, 409]
    assert state(desk)["orders"][0]["pending_paise"] == 60000
    pid = next(r.json()["id"] for r in results if r.is_success)

    def refund(key):
        return desk.post(
            f"/api/payments/{pid}/refunds",
            json={"amount_paise": 40000, "reason": "Partial", "request_key": key},
        )

    assert refund("a").status_code == 409
    key = next(r.json()["payment"]["request_key"] for r in results if r.is_success)
    assert event(desk, request_key=key).is_success
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(refund, ["a", "b"] * 2))
    assert sorted(r.status_code for r in results) == [200, 200, 409, 409]


def event(desk, provider="upi", **changes):
    data = {
        "event_type": "payment.captured",
        "request_key": "p",
        "provider_txn_ref": "txn",
        "provider_event_id": "ev1",
        **changes,
    }
    body = json.dumps(data).encode()
    signature = hmac.digest(b"demo-business-key", body, "sha256").hex()
    return desk.post(
        "/api/webhooks/payments/" + provider,
        content=body,
        headers={"X-Qumi": "", "X-Qumi-Signature": signature},
    )


def test_signed_webhook_replay_provider_and_refund(desk, monkeypatch):
    monkeypatch.delenv("QUMI_WEBHOOK_SECRET", raising=False)
    path = f"/api/orders/{book(desk)}/payments"
    data = {"provider": "upi", "request_key": "p", "amount_paise": 70000}
    assert desk.post(path, json=data, headers={"X-Qumi": ""}).status_code == 403
    payment = desk.post(path, json=data).raise_for_status().json()
    assert desk.post("/api/webhooks/payments/upi", content=b"{}").status_code == 401
    assert (
        desk.post(
            "/api/webhooks/payments/upi", headers={"X-Qumi-Signature": "bad"}
        ).status_code
        == 401
    )
    assert event(desk, provider="other").status_code == 404
    assert event(desk, amount_paise=4).status_code == 409
    assert state(desk)["orders"][0]["pending_paise"] == 70000
    with ThreadPoolExecutor(3) as pool:
        callbacks = list(pool.map(lambda _: event(desk, account_id="shop"), range(3)))
    assert [r.status_code for r in callbacks] == [200, 200, 200]
    assert sorted((r.json()["status"], r.json()["replayed"]) for r in callbacks) == [
        ("duplicate", True),
        ("duplicate", True),
        ("processed", False),
    ]
    order = state(desk)["orders"][0]
    assert order["pending_paise"] == 0 and order["paid_paise"] == 70000
    assert len(order["payments"]) == 1
    assert event(desk, account_id="account-b").is_success
    assert (
        event(desk, account_id="shop", event_type="payment.failed").status_code == 409
    )
    assert event(desk, provider_event_id="ev2", event_type="payment.failed").is_success
    assert state(desk)["orders"][0]["paid_paise"] == 70000
    path = f"/api/payments/{payment['id']}/refunds"
    refund = {"request_key": "r", "amount_paise": 4000, "reason": "Adjustment"}
    assert desk.post(path, json=refund).json()["refund"]["status"] == "pending"
    processed = {
        "provider_event_id": "ev3",
        "event_type": "refund.processed",
        "request_key": "r",
        "provider_refund_ref": "ref",
    }
    assert event(desk, **processed).is_success
    assert event(desk, **processed).json()["replayed"]
    assert state(desk)["orders"][0]["refunded_paise"] == 4000
    with transaction(desk.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(PaymentEvent)) == 4


def test_failed_attempt_and_identifiers(desk, monkeypatch):
    monkeypatch.delenv("QUMI_WEBHOOK_SECRET", raising=False)
    order = book(desk)
    path = f"/api/orders/{order}/payments"
    data = {"provider": "upi", "request_key": "p", "amount_paise": 85000}
    assert desk.post(path, json=data).is_success
    assert event(desk, event_type="payment.failed").is_success
    assert desk.post(
        path, json={**data, "request_key": "retry", "provider_txn_ref": "second"}
    ).is_success
    assert event(desk, provider_event_id="new", request_key="retry").status_code == 409
    assert event(desk, provider_event_id="new").status_code == 409
    assert event(
        desk, provider_event_id="new", request_key=None, provider_txn_ref="second"
    ).is_success
    assert stage(desk, order, "cancel").is_success
    assert desk.post(path, json=data).status_code == 409


def test_webhook_secret_and_refund_after_partial_prep(desk, monkeypatch):
    dish = state(desk)["dishes"][0]
    item = dish.pop("id")
    dish.update(advance_days=1, lag_days=1, prep_units=4)
    assert desk.put(f"/api/dishes/{item}", json=dish).is_success
    order = place(desk, basket()).json()["order"]
    pid = desk.post(
        f"/api/orders/{order['id']}/payments",
        json={"request_key": "p", "provider": "upi", "amount_paise": 1000},
    ).json()["id"]
    monkeypatch.setenv("QUMI_WEBHOOK_SECRET", "test-only")
    assert event(desk).status_code == 401
    body = b'{"event_type":"payment.captured","request_key":"p","provider_event_id":"ev1","provider_txn_ref":"txn"}'
    signature = hmac.digest(b"test-only", body, "sha256").hex()
    assert desk.post(
        "/api/webhooks/payments/upi",
        content=body,
        headers={"X-Qumi": "", "X-Qumi-Signature": signature},
    ).is_success
    stage_result = (
        desk.post(
            f"/api/orders/{order['id']}/stage",
            json={"action": "prepare", "production_date": START.isoformat()},
        )
        .raise_for_status()
        .json()
    )
    assert stage_result["status"] == "confirmed"
    assert (
        desk.post(
            f"/api/payments/{pid}/refunds",
            json={"request_key": "r", "amount_paise": 1000, "reason": "Late"},
        ).status_code
        == 409
    )
