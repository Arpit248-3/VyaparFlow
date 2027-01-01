from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st
from pydantic import SecretStr
from sqlalchemy import delete, update

from backend import database, main
from backend.config import settings
from backend.models import Product, Recipe


@contextmanager
def isolated_shop(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'safety.db'}"
    monkeypatch.setattr(settings, "database_url", SecretStr(url))
    monkeypatch.setattr(settings, "migration_database_url", None)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_api_key", None)
    engine = database.make_engine(url)
    monkeypatch.setattr(database, "engine", engine)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(main.app, headers={"x-vyaparflow": "1"}) as client:
        client.post("/api/demo/sessions").raise_for_status()
        yield client
    engine.dispose()


@pytest.fixture
def shop(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as client:
        yield client


def propose(shop, count, order=None):
    body = {"customer": "Priya", "source": f"{count} cupcakes", "import_key": str(uuid4())}
    if order:
        body["thread_id"] = order["thread_id"]
    message = shop.post("/api/messages", json=body).raise_for_status().json()
    return shop.patch("/api/proposals/" + message["id"], json={
        "sku": "cupcake", "quantity": count, "pickup": "2030-12-22T18:00", "notes": "",
        "version": message["version"], "target_id": order["id"] if order else None,
    }).raise_for_status().json()


def approve(shop, draft):
    return shop.post("/api/proposals/" + draft["id"] + "/decision", json={
        "version": draft["version"], "action": "approve"
    })


def stage(shop, order, action, key, acknowledge=False):
    return shop.post("/api/orders/" + order["id"] + "/stage", json={
        "revision": order["revision"], "action": action, "request_key": key,
        "acknowledge_consumption": acknowledge,
    })


def liners(shop):
    return next(row for row in shop.get("/api/stock").json() if row["name"] == "liners")


def test_shortage_and_stale_stock(shop):
    six = propose(shop, 6)
    assert six["stock"]["alternatives"] == [{"sku": "cupcake", "quantity": 4}]
    assert approve(shop, six).status_code == 409
    four = propose(shop, 4)
    one = approve(shop, propose(shop, 1)).raise_for_status().json()
    assert approve(shop, four).status_code == 409
    assert liners(shop)["reserved"] == 1
    assert shop.get("/api/bakery").json()["orders"] == [one]


@pytest.mark.parametrize("change", ["price", "recipe"])
def test_changed_catalogue_blocks_approval(shop, change):
    draft = propose(shop, 2)
    with database.engine.begin() as connection:
        if change == "price":
            connection.execute(update(Product).where(Product.sku == "cupcake").values(price_paise=9000))
        else:
            connection.execute(delete(Recipe).where(Recipe.sku == "cupcake"))
    assert approve(shop, draft).status_code == 409
    assert liners(shop)["reserved"] == 0
    assert shop.get("/api/history").json() == []


def test_revision_reserves_only_delta_and_cancel_releases(shop):
    original = approve(shop, propose(shop, 4)).raise_for_status().json()
    revised = approve(shop, propose(shop, 3, original)).raise_for_status().json()
    assert liners(shop)["available"] == 1
    assert stage(shop, original, "cancel", "stale").status_code == 409
    cancelled = stage(shop, revised, "cancel", "confirm").raise_for_status().json()
    assert stage(shop, revised, "cancel", "confirm").json() == cancelled
    assert stage(shop, revised, "prepare", "confirm").status_code == 409
    assert liners(shop)["available"] == 4
    assert len(shop.get("/api/history").json()) == 3


def test_prepare_once_and_cancel_after_consumption(shop):
    original = approve(shop, propose(shop, 4)).raise_for_status().json()
    prepared = stage(shop, original, "prepare", "start").raise_for_status().json()
    assert stage(shop, original, "prepare", "start").json() == prepared
    assert stage(shop, prepared, "prepare", "again").status_code == 409
    assert stage(shop, prepared, "cancel", "cancel").status_code == 409
    assert stage(shop, prepared, "cancel", "cancel", True).status_code == 200
    assert liners(shop)["on_hand"] == liners(shop)["reserved"] == 0


def test_preparation_locks_pending_revision_and_preserves_history(shop):
    original = approve(shop, propose(shop, 3)).raise_for_status().json()
    revised = approve(shop, propose(shop, 2, original)).raise_for_status().json()
    pending = propose(shop, 1, revised)
    prepared = stage(shop, revised, "prepare", "start").raise_for_status().json()
    before = shop.get("/api/bakery").json()
    assert approve(shop, pending).status_code == 404
    assert shop.get("/api/bakery").json() == before
    assert before["orders"] == [{k: v for k, v in prepared.items() if k != "consumed"}]
    assert any(row["ingredient"] == "liners" and row["amount"] == 2 for row in prepared["consumed"])
    assert liners(shop)["on_hand"] == 2 and liners(shop)["reserved"] == 0
    assert {entry["kind"]: entry["outcome"]["quantity"] for entry in before["history"]
            if entry["kind"] in ("approve", "change")} == {"approve": 3, "change": 2}


def test_stock_adjustment_and_workspace_guard(shop):
    order = approve(shop, propose(shop, 4)).raise_for_status().json()
    payload = {"ingredient": "liners", "reason": "Recount", "adjustment": -1, "request_key": "adjust"}
    assert shop.post("/api/stock/movements", json=payload).status_code == 409
    payload["adjustment"] = 2
    added = shop.post("/api/stock/movements", json=payload).raise_for_status().json()
    assert shop.post("/api/stock/movements", json=payload).json() == added
    assert shop.post("/api/stock/movements", json={**payload, "adjustment": 3}).status_code == 409
    assert liners(shop)["available"] == 2
    with TestClient(main.app, headers={"x-vyaparflow": "1"}) as other:
        other.post("/api/demo/sessions").raise_for_status()
        assert stage(other, order, "cancel", "other").status_code == 404
        assert other.get("/api/history").json() == []
        assert liners(other)["on_hand"] == 4


@hypothesis_settings(max_examples=10, deadline=None, database=None)
@given(st.lists(st.integers(min_value=1, max_value=8), min_size=1, max_size=6))
def test_safety_lab_reserve_and_release(quantities):
    with (
        TemporaryDirectory() as folder,
        pytest.MonkeyPatch.context() as patch,
        isolated_shop(Path(folder), patch) as client,
    ):
        check_reservations(client, quantities)


def check_reservations(shop, quantities):
    expected = 0
    confirmed = []
    for count in quantities:
        draft = propose(shop, count)
        result = approve(shop, draft)
        if expected + count > 4:
            assert result.status_code == 409
        else:
            confirmed.append(result.raise_for_status().json())
            expected += count
            assert approve(shop, draft).json() == result.json()
        assert liners(shop)["reserved"] == expected
        assert liners(shop)["available"] == 4 - expected
    for order in confirmed:
        stage(shop, order, "cancel", str(uuid4())).raise_for_status()
        expected -= order["quantity"]
        assert liners(shop)["reserved"] == expected
    assert expected == 0
