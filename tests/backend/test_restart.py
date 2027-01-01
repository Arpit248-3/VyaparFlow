import os
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
from alembic import command
from alembic.config import Config
from pydantic import SecretStr

from backend.config import settings


@contextmanager
def server(url):
    env = {
        **os.environ,
        "APP_ENV": "test",
        "DATABASE_URL": url,
        "MIGRATION_DATABASE_URL": url,
        "GEMINI_API_KEY": "",
        "GROQ_API_KEY": "",
        "GROQ_FALLBACK_ENABLED": "false",
    }
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--port",
            "18452",
            "--no-access-log",
        ],
        env=env,
    )
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("Unable to start independent test server")
            try:
                if (
                    httpx.get("http://127.0.0.1:18452/api/ready", timeout=1).status_code
                    == 200
                ):
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.2)
        else:
            raise TimeoutError("Test server failed to become ready")
        yield
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_order_survives_real_restart(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'restart.db'}"
    monkeypatch.setattr(settings, "database_url", SecretStr(url))
    monkeypatch.setattr(settings, "migration_database_url", None)
    command.upgrade(Config("alembic.ini"), "head")
    with httpx.Client(
        base_url="http://127.0.0.1:18452/api", headers={"X-VyaparFlow": "1"}
    ) as client:
        with server(url):
            client.post("/demo/sessions").raise_for_status()
            draft = client.post(
                "/messages",
                json={"customer": "Mira", "source": "Three brownies for pickup"},
            ).json()
            path = f"/proposals/{draft['id']}"
            edited = client.patch(
                path,
                json={
                    "sku": "brownie",
                    "quantity": 3,
                    "pickup": "2030-02-12T16:15",
                    "notes": "",
                    "version": draft["version"],
                },
            ).json()
            approved = client.post(
                path + "/decision",
                json={"action": "approve", "version": edited["version"]},
            ).json()
            assert approved["total_paise"] == 24000
        with server(url):
            assert client.get("/bakery").json()["orders"] == [approved]
