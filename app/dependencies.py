"""FastAPI dependency providers stored on app.state for clean testability."""

from fastapi import Request
from sqlalchemy import Engine

from app.config import Settings
from app.extractors.base import Extractor
from app.storage.base import Storage


def get_app_settings(request: Request) -> Settings:
    """Return runtime Settings from app state."""
    return request.app.state.settings


def get_db_engine(request: Request) -> Engine:
    """Return SQLAlchemy Engine from app state."""
    return request.app.state.engine


def get_storage_backend(request: Request) -> Storage:
    """Return Storage implementation from app state."""
    return request.app.state.storage


def get_optional_extractor(request: Request) -> Extractor | None:
    """Return optional Extractor override (used in tests) or None for default config."""
    return getattr(request.app.state, "extractor_override", None)
