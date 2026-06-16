from __future__ import annotations

from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """Raised when required application configuration is missing or invalid."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    telegram_bot_token: str = Field(default="", validation_alias="TELEGRAM_BOT_TOKEN")
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    gemini_model: str = Field(
        default="gemini-2.5-flash", validation_alias="GEMINI_MODEL"
    )
    bot_username: str = Field(default="", validation_alias="BOT_USERNAME")
    max_text_length: int = Field(
        default=4000, validation_alias="MAX_TEXT_LENGTH", ge=1
    )
    max_output_tokens: int = Field(
        default=300, validation_alias="MAX_OUTPUT_TOKENS", ge=1
    )
    temperature: float = Field(
        default=0.9, validation_alias="TEMPERATURE", ge=0.0, le=2.0
    )
    allowed_chat_ids_csv: str = Field(
        default="", validation_alias="ALLOWED_CHAT_IDS"
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    config_dir: Path = Path("config")

    @field_validator("bot_username")
    @classmethod
    def normalize_bot_username(cls, value: str) -> str:
        return value.strip().removeprefix("@")

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        valid_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in valid_levels:
            raise ValueError(f"Invalid LOG_LEVEL: {value}")
        return normalized

    @model_validator(mode="after")
    def validate_required_values(self) -> "Settings":
        required = (
            ("TELEGRAM_BOT_TOKEN", self.telegram_bot_token),
            ("GEMINI_API_KEY", self.gemini_api_key),
            ("BOT_USERNAME", self.bot_username),
        )
        for env_name, value in required:
            if not value.strip():
                raise ConfigurationError(
                    f"Missing required environment variable: {env_name}"
                )
        # Validate the list during startup rather than on the first message.
        self._parse_allowed_chat_ids()
        return self

    @property
    def allowed_chat_ids(self) -> frozenset[int]:
        return self._parse_allowed_chat_ids()

    def _parse_allowed_chat_ids(self) -> frozenset[int]:
        raw_values = [item.strip() for item in self.allowed_chat_ids_csv.split(",")]
        try:
            return frozenset(int(item) for item in raw_values if item)
        except ValueError as exc:
            raise ConfigurationError(
                "ALLOWED_CHAT_IDS must contain comma-separated integers"
            ) from exc


def load_settings() -> Settings:
    return Settings()
