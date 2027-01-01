"""Check the defensive request boundary from a disposable sample workspace."""

from backend.main import MAX_API_BODY
from tests.backend.test_inventory import isolated_shop


def test_public_budgets_and_expiry(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from backend import database, limits, main, orders
    from backend.config import settings
    from backend.models import RequestBudget

    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "app_env", "production")
        clock = 1800000000
        monkeypatch.setattr(limits, "time", lambda: clock)
        calls = []
        monkeypatch.setattr(orders, "interpret", lambda *args: calls.append(args))
        body = {"customer": "Maya", "source": "Brownies"}
        for _ in range(4):
            assert shop.post("/api/messages", json=body).status_code == 201
        denied = shop.post("/api/messages", json=body)
        assert denied.status_code == 429 and denied.headers["retry-after"] == "60"
        assert len(calls) == 4
        with TestClient(main.app, base_url="https://testserver", headers={"x-vyaparflow": "1"}) as other:
            assert other.post("/api/demo/sessions").status_code == 201
            assert other.post("/api/messages", json=body).status_code == 201
            assert other.delete("/api/reset").status_code == 404
            assert len(other.get("/api/bakery").json()["drafts"]) == 1
        assert len(shop.get("/api/bakery").json()["drafts"]) == 4
        clock += 60
        assert shop.post("/api/messages", json=body).status_code == 201
        with database.engine.begin() as conn:
            table = RequestBudget.__table__
            conn.execute(table.update().where(table.c.bucket == "ai:global").values(used=600))
        assert shop.post("/api/messages", json=body).status_code == 429
        assert len(calls) == 6
        with database.engine.connect() as conn:
            assert conn.scalar(select(table.c.used).where(table.c.bucket == "ai:global")) == 600
        monkeypatch.setattr(orders, "time", lambda: 0)
        for _ in range(9):
            assert shop.post("/api/demo/sessions").status_code == 201
        assert shop.post("/api/demo/sessions").status_code == 429
        monkeypatch.setattr(orders, "time", lambda: orders.LIFETIME)
        assert shop.get("/api/bakery").status_code == 401


def test_public_api_limit_resets(tmp_path, monkeypatch):
    from backend import limits
    from backend.config import settings

    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "app_env", "production")
        now = 1800000000
        monkeypatch.setattr(limits, "time", lambda: now)
        for _ in range(120):
            assert shop.get("/api/stock").status_code == 200
        assert shop.get("/api/stock").status_code == 429
        now += 60
        assert shop.get("/api/stock").status_code == 200


def test_invalid_quantities_and_audio_leave_ledger_untouched(tmp_path, monkeypatch):
    from base64 import b64encode

    with isolated_shop(tmp_path, monkeypatch) as shop:
        draft = shop.post("/api/messages", json={"customer": "Maya", "source": "Brownies"}).json()
        before = shop.get("/api/bakery").json()
        for value in (-1, 0, 101, True, 1.5):
            assert shop.patch("/api/proposals/" + draft["id"], json={
                "version": draft["version"], "quantity": value, "sku": "brownie",
                "pickup": "2030-10-15T12:00", "notes": "",
            }).status_code == 422
        for audio in (b"", b"RIFF", bytes(200), b"RIFF" + bytes(1048573)):
            assert shop.post("/api/voice/transcribe", json={
                "mime": "audio/wav", "audio": b64encode(audio).decode(), "language": "en-IN",
            }).status_code == 422
        assert shop.get("/api/bakery").json() == before


def test_oversize_and_invalid_payloads_leave_workspace_state_unmodified(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        baseline = shop.get("/api/bakery").raise_for_status().json()
        endpoint = "/api/messages"
        oversized = shop.post(
            endpoint,
            headers={"content-type": "application/json"},
            content=(b"x" * size for size in (MAX_API_BODY, 1)),
        )
        assert oversized.status_code == 413
        assert oversized.json() == {"detail": "Request is too large."}
        assert oversized.headers["cache-control"] == "no-store"
        assert shop.post(endpoint, json={"customer": "Mira", "source": "a" * 1601}).status_code == 422
        assert shop.post(
            endpoint,
            headers={"content-type": "application/json"},
            content=b'{"customer":',
        ).status_code == 422
        assert shop.get("/api/bakery").json() == baseline
