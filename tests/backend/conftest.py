"""Fail before test collection imports the application or a database engine."""
import os

import pytest


def pytest_configure():
    if os.getenv("APP_ENV") != "test" or not os.getenv("DATABASE_URL"):
        raise pytest.UsageError(
            "Set APP_ENV=test and an explicit disposable DATABASE_URL. "
            "See docs/EVALUATOR_AUDIT.md for the isolated runner."
        )
    from backend.config import settings

    if settings.app_env != "test" or settings.hosted_profile:
        raise pytest.UsageError("Backend tests require an isolated test database.")
