"""Serve the production frontend and API on the same origin."""

from pathlib import Path

from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.main import app

if settings.app_env != "production":
    raise RuntimeError("Set APP_ENV=production and configure PostgreSQL for this entrypoint.")

frontend = Path(__file__).resolve().parents[1] / "dist"
app.mount("/", StaticFiles(directory=frontend, html=True, check_dir=False), name="frontend")
