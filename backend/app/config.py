"""Ortam değişkenlerinden okunan ayarlar."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Akademik Denetim Platformu"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"

    # SecretStr, anahtarların günlük kayıtlarına yanlışlıkla yazılmasını önler.
    anthropic_api_key: SecretStr = SecretStr("")
    openalex_api_key: SecretStr = SecretStr("")
    crossref_mailto: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
