import os
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    def __init__(self, **values):
        # A test process with an explicit disposable database must never inherit
        # a developer's Neon targets or provider credentials from dotenv.
        if "database_url" in values or (
            os.getenv("APP_ENV") == "test"
            and os.getenv("DATABASE_URL")
            and os.getenv("REQUIRE_PREVIEW", "").lower() != "true"
        ):
            values.setdefault("_env_file", None)
        super().__init__(**values)

    app_env: Literal["local", "test", "production"] = "local"
    database_url: SecretStr = SecretStr("sqlite:///vyaparflow.db")
    migration_database_url: SecretStr | None = None
    preview_database_url: SecretStr | None = None
    production_database_url: SecretStr | None = Field(
        default=None, repr=False, exclude=True
    )
    require_preview: bool = False
    hosted_profile: Literal["evaluator", "owner"] | None = None
    evaluator_database_url: SecretStr | None = None
    owner_access_password: SecretStr | None = Field(default=None, repr=False)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field("gemini-3.5-flash-lite", pattern=r"^[a-zA-Z0-9_.-]+$")
    groq_fallback_enabled: bool = False
    groq_api_key: SecretStr | None = None
    speech_provider: Literal["auto", "whisper", "gemini", "wispr"] = "auto"
    wispr_flow_api_key: SecretStr | None = None
    wispr_speech_fallback: Literal["none", "whisper", "gemini"] = "none"
    speech_evaluation_report: str | None = None
    whisper_model: Literal["whisper-large-v3-turbo", "whisper-large-v3"] = (
        "whisper-large-v3-turbo"
    )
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
    razorpay_key_id: str | None = Field(default=None, repr=False, exclude=True)
    mock_signing_key: SecretStr | None = None

    @model_validator(mode="after")
    def check_databases(self):
        vercel_env = os.getenv("VERCEL_ENV")
        if self.app_env == "test" and (
            self.preview_database_url or self.production_database_url
            or self.evaluator_database_url or self.require_preview
        ):
            raise ValueError("Hosted database settings are forbidden in tests.")
        if vercel_env == "production" and self.hosted_profile is None:
            raise ValueError("A hosted profile must be explicitly configured.")
        if self.hosted_profile:
            if (
                self.app_env != "production"
                or vercel_env == "preview"
                or self.preview_database_url
                or self.require_preview
                or self.migration_database_url
                or not self.mock_signing_key
                or len(self.mock_signing_key.get_secret_value()) < 32
            ):
                raise ValueError("Hosted profiles require isolated runtime settings.")
            if self.hosted_profile == "owner":
                if (
                    self.evaluator_database_url
                    or not self.production_database_url
                    or not self.owner_access_password
                    or len(self.owner_access_password.get_secret_value()) < 32
                ):
                    raise ValueError("Owner deployment requires its database and authentication.")
                self.database_url = self.hosted_url(self.production_database_url, "neondb", "vf_production_app")
            else:
                if self.production_database_url or self.owner_access_password or not self.evaluator_database_url:
                    raise ValueError("Evaluator deployment requires only its dedicated database.")
                self.database_url = self.hosted_url(self.evaluator_database_url, "vf_evaluator", "vf_evaluator_app")
        if vercel_env == "preview" and (
            self.app_env != "production"
            or not self.preview_database_url
            or self.production_database_url is not None
        ):
            raise ValueError("Preview requires an isolated server configuration.")
        if self.preview_database_url is not None:
            self.database_url = self.preview_url()
            runtime = make_url(self.database_url.get_secret_value())
            endpoint, _, region = runtime.host.partition(".")
            direct = runtime.set(host=endpoint.removesuffix("-pooler") + "." + region)
            self.migration_database_url = SecretStr(
                direct.render_as_string(hide_password=False)
            )
        elif not self.hosted_profile and (self.production_database_url is not None or self.require_preview):
            raise ValueError("PREVIEW_DATABASE_URL required. Production is locked.")
        for value in (self.database_url, self.migration_database_url):
            if value is None:
                continue
            url = make_url(value.get_secret_value())
            if url.drivername not in (
                "sqlite",
                "postgresql+psycopg",
                "postgresql+pg8000",
            ):
                raise ValueError("Unsupported database driver")
            if self.app_env == "production" and url.get_backend_name() != "postgresql":
                raise ValueError("Production requires PostgreSQL")
            if self.app_env == "test" and url.get_backend_name() == "postgresql" and (
                url.host != "127.0.0.1" or url.username != "vf_audit"
            ):
                raise ValueError("Tests require an isolated loopback database.")
        key_id = (self.razorpay_key_id or "").strip()
        if key_id.casefold().startswith("rzp_" + "live_"):
            raise ValueError("Live Razorpay keys are blocked in local mode.")
        self.razorpay_key_id = None
        return self

    @staticmethod
    def hosted_url(secret: SecretStr, database: str, role: str) -> SecretStr:
        try:
            url = make_url(secret.get_secret_value())
            if (
                url.drivername != "postgresql+psycopg"
                or not (url.host or "").partition(".")[0].endswith("-pooler")
                or not url.host.endswith(".neon.tech")
                or url.database != database
                or url.username != role
                or not url.password
                or url.query.get("sslmode") not in ("require", "verify-full")
                or url.query.get("channel_binding") != "require"
                or set(url.query) != {"sslmode", "channel_binding"}
            ):
                raise ValueError
        except (ArgumentError, ValueError, TypeError, AttributeError):
            raise ValueError("Invalid hosted database configuration.") from None
        return secret

    def preview_url(self) -> SecretStr:
        def endpoint(url):
            return (url.host or "").lower().split(".")[0].removesuffix("-pooler")

        try:
            preview = make_url(self.preview_database_url.get_secret_value())
            if self.production_database_url:
                production = make_url(self.production_database_url.get_secret_value())
                if endpoint(preview) == endpoint(production):
                    raise ValueError
            if (
                preview.drivername not in ("postgresql", "postgresql+psycopg")
                or not endpoint(preview)
                or not preview.host.lower().endswith(".neon.tech")
                or not preview.database
                or not preview.username
                or not preview.password
                or set(preview.query) - {"sslmode", "channel_binding"}
                or preview.query.get("sslmode", "require")
                not in ("require", "verify-full")
            ):
                raise ValueError
            url = preview.set(drivername="postgresql+psycopg").update_query_dict(
                {
                    "sslmode": preview.query.get("sslmode", "require"),
                    "channel_binding": "require",
                }
            )
            return SecretStr(url.render_as_string(hide_password=False))
        except (ValueError, TypeError, ArgumentError, AttributeError):
            raise ValueError(
                "Invalid or overlapping Neon preview configuration."
            ) from None


settings = Settings()
