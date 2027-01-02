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


def test_hosted_owner_requires_app_authentication(tmp_path, monkeypatch):
    from secrets import token_urlsafe

    import pytest
    from fastapi import WebSocketDisconnect
    from pydantic import SecretStr

    from backend import voice
    from backend.config import settings

    with isolated_shop(tmp_path, monkeypatch) as shop:
        password = token_urlsafe(40)
        monkeypatch.setattr(settings, "hosted_profile", "owner")
        monkeypatch.setattr(settings, "owner_access_password", SecretStr(password))
        for path in ("/api/health", "/api/ready", "/api/bakery"):
            response = shop.get(path)
            assert response.status_code == 401
            assert response.headers["www-authenticate"].startswith("Basic ")
            assert response.headers["cache-control"] == "no-store"
        assert shop.get("/api/bakery", auth=("owner", password)).status_code == 200
        assert shop.get("/api/bakery", headers={"authorization": "Basic !!!"}).status_code == 401
        monkeypatch.setattr(voice, "streaming_enabled", lambda: True)
        with (
            pytest.raises(WebSocketDisconnect) as rejected,
            shop.websocket_connect("/api/voice/stream", headers={"origin": "http://testserver"}),
        ):
            pytest.fail("A workspace cookie alone must not authorize owner voice streaming.")
        assert rejected.value.code == 1008


def test_evaluator_blocks_reset_and_voice_upload(tmp_path, monkeypatch):
    from backend.config import settings

    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "hosted_profile", "evaluator")
        assert shop.get("/api/bakery").json()["evaluator"] is True
        assert shop.post("/api/demo/reset", json={"confirm": "RESET_DEMO_WORKSPACE"}).status_code == 403
        assert shop.post("/api/voice/transcribe", json={}).status_code == 403


def test_hosted_profiles_fail_closed_on_crossed_database_configuration(monkeypatch):
    from secrets import token_urlsafe

    import pytest
    from pydantic import ValidationError

    from backend.config import Settings

    # A disposable test database can supply this variable to the pytest process.
    # The hosted runtime must reject a migration connection.
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    secret = token_urlsafe(40)
    evaluator_url = (
        f"postgresql+psycopg://vf_evaluator_app:{secret}@ep-offline-test-pooler.neon.tech/"
        "vf_evaluator?sslmode=require&channel_binding=require"
    )
    monkeypatch.setenv("VERCEL_ENV", "production")
    with pytest.raises(ValidationError, match="hosted profile"):
        Settings(_env_file=None, app_env="production")
    common = {"_env_file": None, "app_env": "production", "mock_signing_key": secret}
    assert Settings(**common, hosted_profile="evaluator", evaluator_database_url=evaluator_url).hosted_profile == "evaluator"
    with pytest.raises(ValidationError, match="isolated runtime settings"):
        Settings(
            **common, hosted_profile="evaluator", evaluator_database_url=evaluator_url,
            migration_database_url=evaluator_url,
        )
    with pytest.raises(ValidationError, match="Invalid hosted database"):
        Settings(**common, hosted_profile="owner", production_database_url=evaluator_url, owner_access_password=secret)
