"""Object storage abstraction and factory."""

from typing import Protocol

from app.config import Settings


class Storage(Protocol):
    """Interface for storing and retrieving uploaded originals and processed pages."""

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Store bytes under key."""
        ...

    async def get(self, key: str) -> bytes:
        """Retrieve bytes for key, raising FileNotFoundError if missing."""
        ...

    async def delete(self, key: str) -> None:
        """Delete a single key (no-op if missing)."""
        ...

    async def delete_prefix(self, prefix: str) -> None:
        """Delete all objects sharing the given key prefix."""
        ...

    async def exists(self, key: str) -> bool:
        """Return True if key exists in storage."""
        ...


def get_storage(settings: Settings) -> Storage:
    """Create the configured Storage implementation."""
    if settings.storage_backend == "s3":
        from app.storage.s3 import S3Storage

        return S3Storage(
            endpoint_url=settings.s3_endpoint,
            bucket=settings.s3_bucket,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
        )

    from app.storage.local import LocalStorage

    return LocalStorage(base_dir=settings.data_dir / "uploads")
