from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from backend.config import Settings, settings
from scripts.postgres_audit import smoke_app
from scripts.release_audit import is_local_data_or_recording


def test_release_scan_allows_onboarding_webp_and_blocks_disguised_recordings():
    photo = Path(__file__).resolve().parents[2] / "src" / "bakery.webp"
    content = photo.read_bytes()

    assert not is_local_data_or_recording(photo, content)
    assert is_local_data_or_recording(photo, content + b"unexpected trailing data")
    assert is_local_data_or_recording(photo, b"RIFF\x08\x00\x00\x00WAVEfmt ")


@pytest.mark.parametrize(
    "requested,selected",
    [
        ("127.0.0.1:5001", "127.0.0.1:5002"),
        ("preview.invalid", "preview.invalid"),
        ("127.0.0.1:5001", "preview.invalid"),
    ],
)
def test_smoke_server_rejects_other_database_before_startup(monkeypatch, requested, selected):
    monkeypatch.setenv("DATABASE_URL", f"postgresql+psycopg://{requested}/postgres")
    monkeypatch.setattr(
        settings, "database_url", SecretStr(f"postgresql+psycopg://{selected}/postgres")
    )
    with pytest.raises(RuntimeError, match="isolated loopback database"):
        smoke_app()


@pytest.mark.parametrize("field", [
    "database_url", "migration_database_url", "preview_database_url",
    "production_database_url", "evaluator_database_url",
])
def test_test_mode_refuses_hosted_targets_before_connecting(field):
    with pytest.raises(ValidationError, match="database"):
        Settings(
            _env_file=None, app_env="test",
            **{field: "postgresql+psycopg://vf_audit@preview.invalid/postgres"},
        )
