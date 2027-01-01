"""Drive the public local API and reconcile stock and cash independently."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from backend import finance
from backend.interpretation import IST
from tests.backend.test_finance import claim, decide
from tests.backend.test_inventory import approve, isolated_shop, liners, propose, stage


@hypothesis_settings(max_examples=16, deadline=None, database=None)
@given(
    quantity=st.integers(1, 4),
    first_amount=st.integers(1, 40_000),
    second_amount=st.integers(1, 40_000),
    prepare=st.booleans(),
    verify_second=st.booleans(),
    refund_fraction=st.integers(1, 4),
)
def test_replay_and_midnight_keep_stock_and_cash_balanced(
    quantity, first_amount, second_amount, prepare, verify_second, refund_fraction
):
    with TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        clock = datetime(2030, 12, 22, 23, 59, tzinfo=IST)
        patch.setattr(finance, "now", lambda: clock.astimezone(UTC))
        with isolated_shop(Path(folder), patch) as shop:
            draft = propose(shop, quantity)
            order = approve(shop, draft).raise_for_status().json()
            assert approve(shop, draft).json() == order
            assert liners(shop)["reserved"] == quantity

            first = claim(shop, order, first_amount, "before-midnight").raise_for_status().json()
            second = claim(shop, order, second_amount, "after-midnight").raise_for_status().json()
            assert shop.get("/api/day").json()["verified_paise"] == 0
            verified = decide(shop, order, first, "verify-first").raise_for_status().json()
            assert decide(shop, order, first, "verify-first").json() == verified
            assert verified["account"]["outstanding_paise"] == max(0, 8000 * quantity - first_amount)

            if prepare:
                prepared = stage(shop, verified, "prepare", "preparation").raise_for_status().json()
                assert stage(shop, verified, "prepare", "preparation").json() == prepared
                assert stage(shop, prepared, "cancel", "without-acknowledgement").status_code == 409
                assert liners(shop)["on_hand"] == 4 - quantity
                verified = prepared

            clock += timedelta(minutes=2)
            assert decide(shop, order, second, "stale-payment").status_code == 409
            decision = "verify" if verify_second else "reject"
            updated = decide(shop, verified, second, "verify-second", decision).raise_for_status().json()
            assert decide(shop, verified, second, "verify-second", decision).json() == updated

            cancelled = stage(shop, updated, "cancel", "cancellation", prepare).raise_for_status().json()
            assert stage(shop, updated, "cancel", "cancellation", prepare).json() == cancelled
            verified_total = first_amount + (second_amount if verify_second else 0)
            assert cancelled["account"]["refund_due_paise"] == verified_total
            assert cancelled["account"]["outstanding_paise"] == 0
            assert liners(shop)["reserved"] == 0
            assert liners(shop)["on_hand"] == 4 - (quantity if prepare else 0)

            refund_amount = max(1, verified_total // refund_fraction)
            path = f"/api/orders/{order['id']}/refunds"
            refund = {"amount_paise": refund_amount, "revision": cancelled["revision"], "request_key": "refund"}
            assert shop.post(path, json={**refund, "amount_paise": verified_total + 1}).status_code == 409
            refunded = shop.post(path, json=refund).raise_for_status().json()
            assert shop.post(path, json=refund).json() == refunded
            assert refunded["account"]["refund_due_paise"] == verified_total - refund_amount

            last, current = shop.get("/api/week").json()[-2:]
            assert (last["verified_paise"], current["verified_paise"]) == (
                first_amount, second_amount if verify_second else 0,
            )
            assert (last["refunded_paise"], current["refunded_paise"]) == (0, refund_amount)
            assert (last["due_paise"], current["due_paise"]) == (0, 0)
            assert current["refund_due_paise"] == verified_total - refund_amount
            assert len(last["receipt_ids"]) + len(current["receipt_ids"]) == 1 + verify_second
            assert len(current["refund_ids"]) == 1
            assert [row["amount"] for row in last["consumed"] if row["ingredient"] == "liners"] == (
                [quantity] if prepare else []
            )
            assert current["consumed"] == []
