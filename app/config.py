"""Application configuration using pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    backend: Literal["ollama", "openai_compat", "gemini", "paddleocr"] = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3-vl:4b"

    paddleocr_min_confidence: float = 0.5

    openai_compat_url: str = ""
    openai_compat_model: str = ""
    openai_compat_key: str = ""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    storage_backend: Literal["local", "s3"] = "local"
    data_dir: Path = Path("./data")

    s3_endpoint: str = ""
    s3_bucket: str = "rx-digitizer"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    max_upload_mb: int = 10
    max_image_edge: int = 1280
    inference_timeout_s: int = 240
    retention_days: int = 7

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def db_path(self) -> Path:
        return self.data_dir / "rx_digitizer.db"

    @property
    def is_hosted_backend(self) -> bool:
        """Return True if the active extraction backend sends images off-machine."""
        if self.backend == "gemini":
            return True
        if self.backend == "openai_compat" and self.openai_compat_url:
            host = (urlparse(self.openai_compat_url).hostname or "").lower()
            return host not in {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"}
        return False


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
