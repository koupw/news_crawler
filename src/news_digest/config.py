"""Application settings loaded from environment variables / .env file.

Uses pydantic-settings `BaseSettings` for typed configuration with:
- `SecretStr` for SMTP_PASSWORD (masks the value in repr/str)
- Custom env parsing so `MAIL_TO` can be a comma-separated string
  (e.g. `MAIL_TO="a@x.com,b@y.com"` → `["a@x.com", "b@y.com"]`)
"""

from __future__ import annotations

from typing import Any

from pydantic import SecretStr
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

# ---------------------------------------------------------------------------
# Custom env sources: pydantic-settings JSON-parses complex types (list/dict)
# from env vars, so "a@x.com,b@y.com" would fail JSON parsing. We override
# `prepare_field_value` for `mail_to` to split on commas BEFORE the parent's
# JSON logic runs.
# ---------------------------------------------------------------------------


class _CommaListEnvSource(EnvSettingsSource):
    """EnvSettingsSource that parses MAIL_TO as comma-separated."""

    def prepare_field_value(
        self, field_name: str, field: Any, value: Any, value_is_complex: bool
    ) -> Any:
        if field_name == "mail_to" and isinstance(value, str):
            return [x.strip() for x in value.split(",") if x.strip()]
        return super().prepare_field_value(field_name, field, value, value_is_complex)


class _CommaListDotEnvSource(DotEnvSettingsSource):
    """DotEnvSettingsSource that parses MAIL_TO as comma-separated."""

    def prepare_field_value(
        self, field_name: str, field: Any, value: Any, value_is_complex: bool
    ) -> Any:
        if field_name == "mail_to" and isinstance(value, str):
            return [x.strip() for x in value.split(",") if x.strip()]
        return super().prepare_field_value(field_name, field, value, value_is_complex)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class Settings(BaseSettings):
    """SMTP / scheduler configuration.

    SMTP 字段可选——仅为发送邮件所需；dry-run/预览无需配置；mailer 在真正发送时强制校验缺失项。

    Required env vars (only when sending email): SMTP_HOST, SMTP_PORT, SMTP_USER,
        SMTP_PASSWORD, MAIL_FROM, MAIL_TO
    Optional env vars (with defaults): SCHEDULE_TIME, TZ, LOG_LEVEL, SOURCES_FILE
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SMTP — all optional; mailer.send_digest() validates at send-time.
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None

    # Email recipients
    mail_from: str | None = None
    mail_to: list[str] | None = None

    # Scheduler
    schedule_time: str = "08:00"
    tz: str = "Asia/Shanghai"

    # Misc
    log_level: str = "INFO"
    sources_file: str = "config/sources.toml"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Replace default env + dotenv sources with our comma-list aware variants.
        return (
            init_settings,
            _CommaListEnvSource(settings_cls),
            _CommaListDotEnvSource(
                settings_cls,
                env_file=cls.model_config.get("env_file", ".env"),
                env_file_encoding=cls.model_config.get("env_file_encoding", "utf-8"),
            ),
            file_secret_settings,
        )
