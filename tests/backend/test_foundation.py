import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from backend import main
from backend.config import Settings, settings
from backend.database import make_engine


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(settings, "database_url", SecretStr(url))
    monkeypatch.setattr(settings, "migration_database_url", None)
    engine = make_engine(url)
    monkeypatch.setattr(main, "engine", engine)
    yield Config("alembic.ini")
    engine.dispose()


def test_migrations_and_readiness(database):
    with TestClient(main.app) as client:
        assert client.get("/api/ready").status_code == 503
        command.upgrade(database, "head")
        command.upgrade(database, "head")
        command.check(database)
        response = client.get("/api/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        command.downgrade(database, "base")
        assert client.get("/api/ready").status_code == 503


def test_health_is_independent_of_database(database):
    with TestClient(main.app) as client:
        response = client.get("/api/health")
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"
        assert (
            response.headers["x-request-id"]
            != client.get("/api/health").headers["x-request-id"]
        )


def test_database_failure_is_redacted(tmp_path, monkeypatch, caplog):
    engine = make_engine(f"sqlite:///{tmp_path / 'private-marker' / 'missing.db'}")
    monkeypatch.setattr(main, "engine", engine)
    with TestClient(main.app) as client:
        response = client.get("/api/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert "private-marker" not in caplog.text + response.text
    engine.dispose()


def test_production_requires_postgresql():
    with pytest.raises(ValidationError):
        Settings(app_env="production", database_url="sqlite:///example.db")
