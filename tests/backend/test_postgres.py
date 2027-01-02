"""Optional outside scripts/postgres_audit.py. Never run against a shared database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import database, main, orders


@pytest.fixture
def shop(monkeypatch):
    from backend.config import settings

    # Concurrency must be independent of provider availability and interpretation.
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", None)
    if database.engine.dialect.name != "postgresql":
        pytest.skip("Run scripts/postgres_audit.py for isolated PostgreSQL tests")
    if (
        settings.app_env != "test"
        or database.engine.url.host != "127.0.0.1"
        or database.engine.url.username != "vf_audit"
    ):
        pytest.fail("Use scripts/postgres_audit.py to run against a disposable loopback cluster.")
    with TestClient(main.app, headers={"x-vyaparflow": "1"}) as client:
        client.post("/api/demo/sessions").raise_for_status()
        yield client


def draft(client, count, target=None):
    message = (
        client.post(
            "/api/messages",
            json={
                "customer": "Test",
                "source": "Chocolate cupcakes for pickup",
                "import_key": str(uuid4()),
                "thread_id": target["thread_id"] if target else None,
            },
        )
        .raise_for_status()
        .json()
    )
    path = "/api/proposals/" + message["id"]
    saved = (
        client.patch(
            path,
            json={
                "sku": "cupcake",
                "quantity": count,
                "pickup": "2030-09-01T18:00",
                "notes": "",
                "version": message["version"],
                "target_id": target["id"] if target else None,
            },
        )
        .raise_for_status()
        .json()
    )
    return path + "/decision", {"version": saved["version"], "action": "approve"}


def race(shop, first, second):
    gate = Barrier(2)

    def send(request):
        with TestClient(
            main.app, cookies=shop.cookies, headers={"x-vyaparflow": "1"}
        ) as client:
            gate.wait(timeout=10)
            return client.post(request[0], json=request[1])

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(send, (first, second)))


def test_competing_approvals(shop):
    results = race(shop, draft(shop, 4), draft(shop, 4))
    assert sorted(r.status_code for r in results) == [200, 409]
    stock = {row["name"]: row for row in shop.get("/api/stock").json()}
    assert stock["liners"]["reserved"] == 4
    assert stock["liners"]["available"] == 0
    assert len(shop.get("/api/bakery").json()["orders"]) == 1
    assert len(shop.get("/api/history").json()) == 1


def test_shared_public_budget_across_connections(shop, monkeypatch):
    from backend import limits
    from backend.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    now = int(limits.time())
    monkeypatch.setattr(limits, "time", lambda: now)
    path = "/api/messages"
    body = {"customer": "Test", "source": "Brownies"}
    for _ in range(3):
        assert shop.post(path, json=body).status_code == 201
    results = race(shop, (path, body), (path, body))
    assert sorted(response.status_code for response in results) == [201, 429]
    assert len(shop.get("/api/bakery").json()["drafts"]) == 4


def test_concurrent_identical_approval(shop):
    request = draft(shop, 4)
    first, second = race(shop, request, request)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert len(shop.get("/api/bakery").json()["orders"]) == 1
    assert len(shop.get("/api/history").json()) == 1


def test_concurrent_order_changes(shop):
    path, payload = draft(shop, 2)
    original = shop.post(path, json=payload).raise_for_status().json()
    results = race(shop, draft(shop, 3, original), draft(shop, 4, original))
    assert sorted(r.status_code for r in results) == [200, 409]
    winner = next(result.json() for result in results if result.status_code == 200)
    assert winner["revision"] == 2
    assert shop.get("/api/bakery").json()["orders"] == [winner]
    stock = {row["name"]: row for row in shop.get("/api/stock").json()}
    assert stock["liners"]["reserved"] == winner["quantity"]
    assert len(shop.get("/api/history").json()) == 2


def test_rollback_after_reservation(shop, monkeypatch):
    path, body = draft(shop, 4)
    before = shop.get("/api/bakery").json()
    stock = shop.get("/api/stock").json()

    def fail(*args):
        raise RuntimeError("Injected transaction failure")

    monkeypatch.setattr(orders, "record", fail)
    assert shop.post(path, json=body).status_code == 500
    assert shop.get("/api/bakery").json() == before
    assert shop.get("/api/stock").json() == stock
    assert shop.get("/api/history").json() == []


def test_simultaneous_claim_verification(shop):
    check_simultaneous_verification(shop)


def check_simultaneous_verification(shop):
    path, body = draft(shop, 3)
    order = shop.post(path, json=body).raise_for_status().json()
    base = "/api/orders/" + order["id"] + "/claims"
    claim = (
        shop.post(
            base,
            json={
                "reference": "receipt1",
                "amount_paise": 10000,
                "request_key": "report1",
            },
        )
        .raise_for_status()
        .json()
    )
    path = base + "/" + claim["id"] + "/decision"
    body = {"revision": order["revision"], "action": "verify"}
    results = race(
        shop,
        (path, {**body, "request_key": "verify1"}),
        (path, {**body, "request_key": "verify2"}),
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    balance = shop.get("/api/bakery").json()["orders"][0]["account"]
    assert balance["verified_paise"] == 10000
    assert balance["outstanding_paise"] == 14000
    assert shop.get("/api/day").json()["verified_paise"] == 10000


def test_cancel_racing_preparation_commits_one_transition(shop):
    path, body = draft(shop, 3)
    order = shop.post(path, json=body).raise_for_status().json()
    stage = "/api/orders/" + order["id"] + "/stage"
    results = race(shop, *[
        (stage, {"revision": order["revision"], "action": action, "request_key": action})
        for action in ("prepare", "cancel")
    ])
    assert sorted(result.status_code for result in results) == [200, 409]
    current = shop.get("/api/bakery").json()["orders"][0]
    assert current["revision"] == 2
    assert current["status"] in ("preparing", "cancelled")
    stock = {row["name"]: row for row in shop.get("/api/stock").json()}
    assert stock["liners"]["reserved"] == 0
    assert stock["liners"]["on_hand"] == (1 if current["status"] == "preparing" else 4)
    assert len(shop.get("/api/history").json()) == 2


def test_concurrent_razorpay_verify_and_webhook_no_double_credit(shop):
    import json

    from backend import mock_payments

    path, body = draft(shop, 2)
    order = shop.post(path, json=body).raise_for_status().json()
    created = (
        shop.post(
            "/api/payments/mock/orders",
            json={"order_id": order["id"], "payment_scope": "full"},
        )
        .raise_for_status()
        .json()
    )
    rzp_order_id = created["razorpay_order_id"]
    rzp_payment_id = "pay_" + uuid4().hex
    checkout_sig = mock_payments.sign_hmac_sha256(
        mock_payments.LOCAL_SIMULATOR_KEY_SECRET,
        f"{rzp_order_id}|{rzp_payment_id}".encode(),
    )
    wh_raw = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": rzp_payment_id,
                        "order_id": rzp_order_id,
                        "amount": created["amount_paise"],
                        "currency": "INR",
                    }
                }
            },
        }
    ).encode("utf-8")
    wh_sig = mock_payments.sign_hmac_sha256(
        mock_payments.LOCAL_SIMULATOR_WEBHOOK_SECRET, wh_raw
    )

    gate = Barrier(2)

    def call_verify():
        with TestClient(
            main.app, cookies=shop.cookies, headers={"x-vyaparflow": "1"}
        ) as c:
            gate.wait(timeout=10)
            return c.post(
                "/api/payments/mock/verify",
                json={
                    "razorpay_order_id": rzp_order_id,
                    "razorpay_payment_id": rzp_payment_id,
                    "razorpay_signature": checkout_sig,
                },
            )

    def call_webhook():
        with TestClient(main.app) as c:
            gate.wait(timeout=10)
            return c.post(
                "/api/payments/mock/webhook",
                content=wh_raw,
                headers={
                    "x-mock-signature": wh_sig,
                    "x-mock-event-id": "evt_" + uuid4().hex,
                    "content-type": "application/json",
                },
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(call_verify)
        f2 = pool.submit(call_webhook)
        r1, r2 = f1.result(), f2.result()

    assert r1.status_code == 200
    assert r2.status_code == 200
    current = shop.get("/api/bakery").json()["orders"][0]
    assert current["account"]["verified_paise"] == created["amount_paise"]
    assert current["account"]["outstanding_paise"] == 0
    assert len(current["account"]["claims"]) == 1
