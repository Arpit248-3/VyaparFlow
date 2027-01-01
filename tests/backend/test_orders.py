import json

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend import database, main
from backend.config import settings

HEADERS = {"x-vyaparflow": "1"}
MESSAGE = {
    "customer": "Riya",
    "source": "Please keep two 1 kg eggless chocolate cakes for pickup on 5 May 2030 at 4 pm.",
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'orders.db'}"
    monkeypatch.setattr(settings, "database_url", SecretStr(url))
    monkeypatch.setattr(settings, "migration_database_url", None)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "groq_fallback_enabled", False)
    monkeypatch.setattr(settings, "groq_api_key", None)
    engine = database.make_engine(url)
    monkeypatch.setattr(database, "engine", engine)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(main.app, headers=HEADERS) as client:
        assert client.get("/api/bakery").status_code == 401
        assert client.post("/api/demo/sessions").status_code == 201
        yield client
    engine.dispose()


def details(version):
    return {
        "sku": "cake-1",
        "quantity": 2,
        "pickup": "2030-05-05T16:00",
        "notes": "Happy birthday",
        "version": version,
    }


def test_approval_and_restart(client, monkeypatch):
    draft = client.post("/api/messages", json=MESSAGE).json()
    assert draft["mode"] == "manual"
    path = f"/api/proposals/{draft['id']}"
    decision = {"action": "approve", "version": 1}
    assert client.post(path + "/decision", json=decision).status_code == 422
    assert client.patch(path, json={**details(1), "total_paise": 1}).status_code == 422
    edited = client.patch(path, json=details(1)).json()
    assert edited["total_paise"] == 160000
    assert client.get("/api/bakery").json()["orders"] == []
    assert client.post(path + "/decision", json=decision).status_code == 409
    decision["version"] = edited["version"]
    order = client.post(path + "/decision", json=decision).json()
    assert order["total_paise"] == 160000
    assert client.post(path + "/decision", json=decision).json() == order
    database.engine.dispose()
    restarted = database.make_engine(settings.database_url.get_secret_value())
    monkeypatch.setattr(database, "engine", restarted)
    with TestClient(main.app, cookies=client.cookies) as fresh:
        assert fresh.get("/api/bakery").json()["orders"] == [order]
    restarted.dispose()


def test_rejection_and_isolation(client):
    draft = client.post("/api/messages", json=MESSAGE).json()
    path = f"/api/proposals/{draft['id']}"
    with TestClient(main.app, headers=HEADERS) as other:
        other.post("/api/demo/sessions")
        assert other.get("/api/bakery").json()["drafts"] == []
        assert other.patch(path, json=details(1)).status_code == 404
        assert (
            other.post(
                path + "/decision", json={"version": 1, "action": "reject"}
            ).status_code
            == 404
        )
    assert (
        client.post(
            path + "/decision", json={"version": 1, "action": "reject"}
        ).status_code
        == 200
    )
    assert client.get("/api/bakery").json()["orders"] == []
    assert client.get("/api/bakery").json()["drafts"] == []


def test_write_guard(client):
    assert (
        client.post(
            "/api/messages", headers={"sec-fetch-site": "cross-site"}, json=MESSAGE
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/messages", headers={"x-vyaparflow": ""}, json=MESSAGE
        ).status_code
        == 403
    )
    assert (
        client.post("/api/messages", json={**MESSAGE, "source": "x" * 1601}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "variant",
    [
        "valid",
        "malformed",
        "wrong_sku",
        "price",
        "timeout",
        "wrong_period",
        "missing_time",
        "copied_notes",
        "ordinary_request",
    ],
)
def test_provider_transport(client, monkeypatch, variant):
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("test-only"))
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.1-flash-lite")
    value = details(1)
    del value["version"]
    value["intent"] = "order"
    if variant == "wrong_sku":
        value["sku"] = "unknown"
    if variant == "price":
        value["price"] = 1
    message = MESSAGE.copy()
    if variant == "copied_notes":
        value["notes"] = message["source"].rstrip(".")
    if variant == "ordinary_request":
        value["notes"] = "rakh dena"
    if variant == "wrong_period":
        value["pickup"] = "2030-05-05T04:00"
    if variant == "missing_time":
        message["source"] = "Two eggless chocolate cakes for pickup on 5 May 2030."
        value["pickup"] = "2030-05-05T00:00"

    def fake_post(url, **kwargs):
        assert url.endswith("/gemini-3.1-flash-lite:generateContent")
        assert kwargs["headers"]["x-goog-api-key"] == "test-only"
        assert "test-only" not in url
        config = kwargs["json"]["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert config["responseJsonSchema"]["additionalProperties"] is False
        assert kwargs["json"]["contents"][0]["parts"][0]["text"] == message["source"]
        if variant == "timeout":
            raise httpx.ReadTimeout("offline")
        content = "{" if variant == "malformed" else json.dumps(value)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": content}]}}
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    draft = client.post("/api/messages", json=message).json()
    assert draft["source"] == message["source"]
    assert client.get("/api/bakery").json()["drafts"] == [draft]
    if variant == "missing_time":
        assert draft["mode"] == "ai"
        assert draft["pickup"] is None
        assert draft["total_paise"] == 160000
        decision = {"action": "approve", "version": draft["version"]}
        assert (
            client.post(
                f"/api/proposals/{draft['id']}/decision", json=decision
            ).status_code
            == 422
        )
        assert client.get("/api/bakery").json()["orders"] == []
        return
    if variant in ("copied_notes", "ordinary_request"):
        assert draft["notes"] == ""
    valid = variant in ("valid", "copied_notes", "ordinary_request")
    assert draft["mode"] == ("ai" if valid else "manual")
    assert draft["total_paise"] == (160000 if valid else None)
    assert client.get("/api/bakery").json()["orders"] == []


@pytest.mark.parametrize(
    "failure,expected",
    [
        (429, ["gemini", "groq"]),
        (404, ["gemini", "groq"]),
        (503, ["gemini", "gemini", "groq"]),
        ("timeout", ["gemini", "gemini", "groq"]),
        ("recover", ["gemini", "gemini"]),
        ("fallback_down", ["gemini", "groq"]),
        ("disabled", ["gemini"]),
        ("missing_key", ["gemini"]),
        ("missing_primary", []),
        (401, ["gemini"]),
        (403, ["gemini"]),
        ("blocked", ["gemini"]),
        ("unclear", ["gemini"]),
        ("invalid", ["gemini"]),
        ("missing_fields", ["gemini"]),
        ("past", ["gemini"]),
    ],
)
def test_failover_boundaries(client, monkeypatch, failure, expected):
    monkeypatch.setattr(
        settings,
        "gemini_api_key",
        None if failure == "missing_primary" else SecretStr("test-g"),
    )
    monkeypatch.setattr(
        settings,
        "groq_api_key",
        None if failure == "missing_key" else SecretStr("test-f"),
    )
    monkeypatch.setattr(settings, "groq_fallback_enabled", failure != "disabled")
    calls = []
    value = details(1)
    del value["version"]
    value["intent"] = "order"

    def fake_post(url, **kwargs):
        assert kwargs["timeout"] == 6
        assert "test-" not in url
        if url.startswith("https://api.groq.com/"):
            calls.append("groq")
            assert kwargs["headers"]["Authorization"] == "Bearer test-f"
            payload = kwargs["json"]
            assert payload["model"] == settings.groq_model
            assert payload["messages"][1]["content"] == MESSAGE["source"]
            assert payload["response_format"]["json_schema"]["strict"]
            if failure == "fallback_down":
                return httpx.Response(503)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": json.dumps(value)},
                        }
                    ]
                },
            )
        calls.append("gemini")
        if isinstance(failure, int):
            return httpx.Response(failure)
        if failure in ("disabled", "missing_key", "fallback_down"):
            return httpx.Response(429)
        if failure == "timeout" or (failure == "recover" and len(calls) == 1):
            raise httpx.ReadTimeout("offline")
        if failure == "blocked":
            return httpx.Response(
                200, json={"promptFeedback": {"blockReason": "SAFETY"}}
            )
        if failure == "unclear":
            value["intent"] = "unclear"
        if failure == "invalid":
            value["quantity"] = -1
        if failure == "missing_fields":
            value["quantity"] = None
        if failure == "past":
            value["pickup"] = "2001-02-03T04:00"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(value)}]},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    draft = client.post("/api/messages", json=MESSAGE).json()
    assert calls == expected
    state = client.get("/api/bakery").json()
    assert state["drafts"] == [draft]
    assert state["orders"] == []
    assert draft["source"] == MESSAGE["source"]
    path = f"/api/proposals/{draft['id']}/decision"
    decision = {"version": draft["version"], "action": "approve"}
    if failure in (429, 404, 503, "timeout", "recover"):
        assert draft["mode"] == "ai"
        assert draft["total_paise"] == 160000
        order = client.post(path, json=decision).json()
        assert client.post(path, json=decision).json() == order
        assert client.get("/api/bakery").json()["orders"] == [order]
        assert calls == expected
    else:
        assert draft["total_paise"] is None
        assert draft["mode"] == ("ai" if failure == "missing_fields" else "manual")
        assert client.post(path, json=decision).status_code == 422
        assert client.get("/api/bakery").json()["orders"] == []
