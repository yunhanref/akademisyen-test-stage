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
    gemini_api_key: SecretStr = SecretStr("")
    # Ücretsiz katmanda büyük modeller sık sık zaman aşımına uğruyor (docs/04-veri-ve-yz.md).
    gemini_model: str = "gemini-3.5-flash-lite"
    openalex_api_key: SecretStr = SecretStr("")
    crossref_mailto: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
