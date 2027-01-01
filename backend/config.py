from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    app_env: Literal["local", "test", "production"] = "local"
    database_url: SecretStr = SecretStr("sqlite:///vyaparflow.db")
    migration_database_url: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field("gemini-3.5-flash-lite", pattern=r"^[a-zA-Z0-9_.-]+$")
    groq_fallback_enabled: bool = False
    groq_api_key: SecretStr | None = None
    speech_provider: Literal["auto", "whisper", "gemini", "wispr"] = "auto"
    wispr_flow_api_key: SecretStr | None = None
    wispr_speech_fallback: Literal["none", "whisper", "gemini"] = "none"
    speech_evaluation_report: str | None = None
    whisper_model: Literal["whisper-large-v3-turbo", "whisper-large-v3"] = "whisper-large-v3-turbo"
    gemini_speech_fallback: bool = True
    groq_model: str = Field(
        "openai/gpt-oss-20b", pattern=r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$"
    )
    minimum_pickup_notice_minutes: int = Field(0, ge=0, le=43200)
    qumi_voice_bridge: bool = False
    qumi_port: int = Field(8765, ge=1, le=65535)
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_access_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_default_workspace_id: str | None = None
    whatsapp_unofficial_bridge_enabled: bool = False
    waha_webhook_secret: SecretStr | None = None
    razorpay_key_id: str | None = None
    razorpay_key_secret: SecretStr | None = None
    razorpay_webhook_secret: SecretStr | None = None

    @model_validator(mode="after")
    def check_databases(self):
        for value in (self.database_url, self.migration_database_url):
            if value is None:
                continue
            url = make_url(value.get_secret_value())
            if url.drivername not in ("sqlite", "postgresql+psycopg", "postgresql+pg8000"):
                raise ValueError("Unsupported database driver")
            if self.app_env == "production" and url.get_backend_name() != "postgresql":
                raise ValueError("Production requires PostgreSQL")
        key_id = (self.razorpay_key_id or "").strip()
        self.razorpay_key_id = key_id or None
        if key_id:
            if key_id.casefold().startswith("rzp_" + "live_"):
                raise ValueError(
                    "Live Razorpay keys are blocked in local mode; use a Test Mode key."
                )
            if not key_id.startswith("rzp_" + "test_"):
                raise ValueError(
                    "RAZORPAY_KEY_ID must use Test Mode prefix."
                )
        return self


settings = Settings()
