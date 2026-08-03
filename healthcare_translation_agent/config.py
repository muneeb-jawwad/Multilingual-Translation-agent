"""Environment-backed application configuration."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_CONFIG_DIR = Path(__file__).resolve().parent


def _load_language_map() -> dict[str, str]:
    path = _CONFIG_DIR / "config" / "language_map.json"
    if not path.exists():
        path = _CONFIG_DIR / "language_map.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional local .env file."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().with_name(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Multilingual Translation Agent"
    environment: str = "development"
    log_level: str = "INFO"
    mistral_api_key: str | None = Field(default=None, repr=False)
    mistral_model: str = "mistral-small-latest"
    mistral_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    mistral_tts_model: str = "voxtral-mini-tts-2603"
    mistral_tts_voice_id: str = Field(
        default="c69964a6-ab8b-4f8a-9465-ec0925096ec8", repr=False
    )
    groq_api_key: str | None = Field(default=None, repr=False)
    groq_model: str = "whisper-large-v3"
    groq_speech_model: str = "whisper-large-v3"
    groq_timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    websocket_queue_max_size: int = Field(default=20, ge=1, le=1000)
    websocket_buffer_max_bytes: int = Field(default=65536, ge=1, le=10 * 1024 * 1024)
    websocket_buffer_max_chunks: int = Field(default=8, ge=1, le=1000)
    websocket_utterance_silence_seconds: float = Field(default=0.35, gt=0, le=30)

    telnyx_api_key: str | None = Field(default=None, repr=False)
    telnyx_default_language: str = "English"
    telnyx_buffer_max_bytes: int = Field(default=65536, ge=1, le=10 * 1024 * 1024)
    telnyx_buffer_max_chunks: int = Field(default=10, ge=1, le=1000)
    telnyx_utterance_silence_seconds: float = Field(default=1.0, gt=0, le=30)
    telnyx_public_url: str = ""
    whatsapp_api_token: str | None = Field(default=None, repr=False)
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_default_language: str = "English"

    telnyx_number_languages: dict[str, str] = Field(
        default_factory=_load_language_map, repr=False
    )

    @field_validator("telnyx_number_languages", mode="before")
    @classmethod
    def _merge_env_and_file(cls, value: dict | None) -> dict:
        if value and isinstance(value, dict) and value:
            return value
        return _load_language_map()


@lru_cache
def get_settings() -> Settings:
    """Return a cached configuration object for the process lifetime."""
    return Settings()
